import hashlib
import json
import os
from pathlib import Path
from queue import Queue
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, Mock, patch
from urllib.error import HTTPError, URLError

from app import (
    AssistantApp,
    acquire_single_instance,
    build_gemini_request,
    gemini_url,
    ensure_ollama_ready,
    extract_direct_urls,
    extract_vehicle_listings,
    load_conversations,
    model_generation_options,
    needs_web_research,
    quick_greeting_reply,
    rounded_rectangle_points,
    save_conversations,
    save_response_file,
)
from updater import (
    GITHUB_REPOSITORY,
    INSTALLER_NAME,
    _validate_github_url,
    download_verified_installer,
    get_latest_update,
    launch_update_helper,
    parse_version,
)


class VehicleListingTests(unittest.TestCase):
    def test_extracts_only_car_listings_inside_price_range(self):
        html = """
        <script>
        var adverts = [
          {"Id":1,"CategoryName":"Otomobil / Peugeot / 407"},
          {"Id":2,"CategoryName":"Otomobil / Opel / Corsa"},
          {"Id":3,"CategoryName":"Ticari Araçlar / Kamyon & Kamyonet"}
        ];
        </script>
        <table>
          <tr id="listing1">
            <td></td><td>Peugeot 407 1.6 HDi Comfort</td>
            <td>PEUGEOT Comfort ilanı</td><td>2006</td><td>250.000 TL</td>
            <td><a href="/ilan/peugeot-407/1"></a></td>
          </tr>
          <tr id="listing2">
            <td></td><td>Opel Corsa</td><td>Corsa ilanı</td><td>2012</td>
            <td>450.001 TL</td><td><a href="/ilan/opel-corsa/2"></a></td>
          </tr>
          <tr id="listing3">
            <td></td><td>Ford Trucks Transit</td><td>Kamyonet ilanı</td>
            <td>2004</td><td>300.000 TL</td>
            <td><a href="/ilan/ford-transit/3"></a></td>
          </tr>
        </table>
        """

        listings = extract_vehicle_listings(html, (250_000, 450_000))

        self.assertEqual(len(listings), 1)
        self.assertEqual(listings[0]["model"], "Peugeot 407 1.6 HDi Comfort")
        self.assertEqual(listings[0]["year"], "2006")
        self.assertEqual(listings[0]["price"], 250_000)
        self.assertEqual(listings[0]["url"], "https://www.arabam.com/ilan/peugeot-407/1")

    def test_accepts_upper_price_boundary(self):
        html = """
        <script>var adverts = [{"Id":4,"CategoryName":"Otomobil / Opel / Corsa"}];</script>
        <tr id="listing4">
          <td></td><td>Opel Corsa</td><td>Corsa ilanı</td><td>2012</td>
          <td>450.000 TL</td><td><a href="/ilan/opel-corsa/4"></a></td>
        </tr>
        """

        listings = extract_vehicle_listings(html, (250_000, 450_000))

        self.assertEqual([listing["price"] for listing in listings], [450_000])


class DirectWebSourceTests(unittest.TestCase):
    def test_extracts_and_normalizes_urls_and_domains(self):
        urls = extract_direct_urls(
            "Şu siteyi araştır: www.example.com/page?item=2, ayrıca https://news.example.org/story."
        )

        self.assertEqual(
            urls,
            [
                "https://www.example.com/page?item=2",
                "https://news.example.org/story",
            ],
        )

    def test_url_alone_triggers_web_research_and_email_is_not_a_url(self):
        self.assertTrue(needs_web_research("https://example.com/article"))
        self.assertEqual(extract_direct_urls("Mail: person@example.com"), [])


class LocalAppSupportTests(unittest.TestCase):
    def test_simple_greeting_uses_local_reply_without_starting_gemini_request(self):
        app = AssistantApp.__new__(AssistantApp)
        app.busy = False
        app.updating = False
        app.input = Mock()
        app.input.get.return_value = "Selam!"
        app.append_message = Mock()
        app.send_button = Mock()
        app.events = Queue()

        with patch("app.threading.Thread") as thread:
            app.send()

        thread.assert_not_called()
        self.assertEqual(
            app.events.get_nowait(),
            ("chunk", quick_greeting_reply("Selam!")),
        )
        self.assertEqual(
            app.events.get_nowait(),
            ("done", ("Selam!", quick_greeting_reply("Selam!"))),
        )

    def test_retries_gemini_503_before_returning_streamed_answer(self):
        app = AssistantApp.__new__(AssistantApp)
        app.events = Queue()
        payload = json.dumps({
            "messages": [
                {"role": "system", "content": "Sen yardımcımsın."},
                {"role": "user", "content": "Merhaba"},
            ],
        }).encode("utf-8")
        unavailable = HTTPError(
            "https://example.com", 503, "Unavailable", {"Retry-After": "5"}, None
        )
        fallback_unavailable = HTTPError(
            "https://example.com", 503, "Unavailable", {}, None
        )
        response = MagicMock()
        response.__enter__.return_value = response
        response.__iter__.return_value = iter([
            b'data: {"candidates":[{"content":{"parts":[{"text":"Merhaba"}]}}]}\n',
        ])

        with (
            patch("app.GEMINI_API_KEY", "test-secret"),
            patch(
                "app.urlopen",
                side_effect=[unavailable, fallback_unavailable, response],
            ) as urlopen,
            patch("app.time.sleep") as sleep,
        ):
            app.request_model(payload, "Merhaba")

        self.assertEqual(urlopen.call_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [5, 4])
        self.assertEqual(
            [app.events.get_nowait() for _ in range(4)],
            [
                ("status", "Gemini yoğun; 5 saniye sonra yeniden deneniyor (1/3)."),
                ("status", "Gemini yoğun; 4 saniye sonra yeniden deneniyor (2/3)."),
                ("chunk", "Merhaba"),
                ("done", ("Merhaba", "Merhaba")),
            ],
        )

    def test_builds_gemini_request_without_sending_a_key_in_payload(self):
        with patch("app.GEMINI_API_KEY", "test-secret"):
            payload = build_gemini_request([
                {"role": "system", "content": "Sen yardımcımsın."},
                {"role": "user", "content": "Merhaba"},
                {"role": "assistant", "content": "Selam"},
            ], stream=True)

        self.assertEqual(
            payload["systemInstruction"]["parts"][0]["text"],
            "Sen yardımcımsın.",
        )
        self.assertEqual(payload["contents"][0]["role"], "user")
        self.assertEqual(payload["contents"][1]["role"], "model")
        self.assertNotIn("test-secret", json.dumps(payload))

    def test_builds_gemini_url_for_configured_model(self):
        with (
            patch("app.GEMINI_API_KEY", "test-secret"),
            patch("app.GEMINI_MODEL", "gemini-3.8-flash"),
        ):
            url = gemini_url(stream=True)

        self.assertEqual(
            url,
            "https://generativelanguage.googleapis.com/v1beta/models/"
            "gemini-3.8-flash:streamGenerateContent?key=test-secret&alt=sse",
        )

    @unittest.skipUnless(os.name == "nt", "Windows mutex behavior")
    def test_only_one_process_can_acquire_the_app_mutex(self):
        mutex_name = f"Local\\Caylak-Test-{os.getpid()}"
        self.assertTrue(acquire_single_instance(mutex_name))
        self.assertFalse(acquire_single_instance(mutex_name))

    def test_launches_detached_update_helper_with_install_paths(self):
        powershell = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            install_directory = root / "Caylak App"
            install_directory.mkdir()
            installer = root / "Caylak-Kurulum.exe"
            installer.write_bytes(b"test installer")
            with (
                patch("updater.shutil.which", return_value=powershell),
                patch("updater.subprocess.Popen") as popen,
                patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}),
            ):
                launch_update_helper(
                    installer,
                    install_directory,
                    install_directory / "Çaylak.exe",
                    4321,
                )

            command = popen.call_args.args[0]
            environment = popen.call_args.kwargs["env"]
            helper_script = Path(command[command.index("-File") + 1])
            script_text = helper_script.read_text(encoding="utf-8-sig")
            self.assertIn("-File", command)
            self.assertNotIn("-EncodedCommand", command)
            self.assertIn("Installer completed successfully.", script_text)
            self.assertIn(str(installer.resolve()), command)
            self.assertIn(str(install_directory.resolve()), command)
            self.assertEqual(environment["GEMINI_API_KEY"], "test-key")
            self.assertNotIn("CAYLAK_UPDATE_PARENT_PID", environment)

    def test_starts_ollama_when_api_is_unavailable(self):
        with (
            patch("app.get_ollama_models", side_effect=[URLError("refused"), {"gemma3:4b"}]),
            patch("app.find_ollama_executable", return_value=Path("ollama.exe")),
            patch("app.subprocess.Popen") as popen,
            patch("app.time.sleep"),
        ):
            ensure_ollama_ready("gemma3:4b")

        popen.assert_called_once()

    def test_reports_when_selected_model_is_not_installed(self):
        with patch("app.get_ollama_models", return_value={"gemma3:4b"}):
            with self.assertRaisesRegex(RuntimeError, r"ollama pull qwen2.5:7b"):
                ensure_ollama_ready("qwen2.5:7b")

    def test_saves_response_as_utf8(self):
        content = "Merhaba, Çaylak!"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "yanit.txt"
            save_response_file(path, content)

            self.assertEqual(path.read_text(encoding="utf-8"), content)

    def test_normal_chat_uses_smaller_generation_budget_than_research(self):
        chat_options = model_generation_options(False)
        research_options = model_generation_options(True)

        self.assertLess(chat_options["num_predict"], research_options["num_predict"])
        self.assertLess(chat_options["num_ctx"], research_options["num_ctx"])

    def test_streamed_chunks_are_rendered_together(self):
        app = AssistantApp.__new__(AssistantApp)
        app.events = Queue()
        app.events.put(("chunk", "Merhaba"))
        app.events.put(("chunk", "!"))
        app.events.put(("done", ("Selam", "Merhaba!")))
        app.reply_started = False
        app.append_tagged = Mock()
        app.history = []
        app.append = Mock()
        app.status = Mock()
        app.busy = True
        app.send_button = Mock()
        app.root = Mock()
        app.output = Mock()
        app.save_completed_turn = Mock()
        app.pending_is_research = False

        app.process_events()

        self.assertIn(
            ("Merhaba!",),
            [call.args for call in app.append.call_args_list],
        )
        self.assertEqual(len([call for call in app.append.call_args_list if call.args == ("Merhaba!",)]), 1)

    def test_conversation_history_round_trips_research_metadata(self):
        history = [{
            "id": "test-conversation",
            "title": "Güncel araştırma",
            "created_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
            "messages": [
                {"role": "user", "content": "Bugün ne oldu?", "research": True},
                {"role": "assistant", "content": "Kaynaklı yanıt."},
            ],
        }]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Caylak" / "conversations.json"
            save_conversations(path, history)

            self.assertEqual(load_conversations(path), history)

    def test_completed_research_turn_is_saved_and_indexed_in_both_lists(self):
        app = AssistantApp.__new__(AssistantApp)
        app.conversations = []
        app.active_conversation_id = None
        app.chat_listbox = Mock()
        app.research_listbox = Mock()
        app._chat_ids = []
        app._research_ids = []
        app._refreshing_sidebar = False

        with TemporaryDirectory() as directory:
            app.history_store_path = Path(directory) / "history.json"
            app.save_completed_turn("Araştır güncel haberleri", "Kaynaklı yanıt.", True)

            stored = load_conversations(app.history_store_path)

        self.assertEqual(stored[0]["messages"][0]["content"], "Araştır güncel haberleri")
        self.assertTrue(stored[0]["messages"][0]["research"])
        self.assertEqual(stored[0]["messages"][1]["content"], "Kaynaklı yanıt.")
        app.chat_listbox.insert.assert_called_once()
        app.research_listbox.insert.assert_called_once()

    def test_rounded_rectangle_points_stay_inside_requested_bounds(self):
        points = rounded_rectangle_points(2, 3, 102, 83, 16)
        xs = points[0::2]
        ys = points[1::2]

        self.assertGreater(len(points), 16)
        self.assertGreaterEqual(min(xs), 2)
        self.assertLessEqual(max(xs), 102)
        self.assertGreaterEqual(min(ys), 3)
        self.assertLessEqual(max(ys), 83)

    def test_release_version_and_asset_urls_are_validated(self):
        self.assertEqual(parse_version("v1.2.3"), (1, 2, 3))
        with self.assertRaises(ValueError):
            parse_version("latest")
        with self.assertRaisesRegex(RuntimeError, "güvenli bir GitHub"):
            _validate_github_url("https://example.com/installer.exe")
        with self.assertRaisesRegex(RuntimeError, "beklenen GitHub deposundan"):
            _validate_github_url(
                "https://github.com/other/project/releases/download/v1.0.1/installer.exe",
                release_asset=True,
                asset_name=INSTALLER_NAME,
                tag="v1.0.1",
            )
        with self.assertRaisesRegex(RuntimeError, "beklenen GitHub deposundan"):
            _validate_github_url(
                f"https://github.com/{GITHUB_REPOSITORY}/releases/download/v1.0.1/other.exe",
                release_asset=True,
                asset_name=INSTALLER_NAME,
                tag="v1.0.1",
            )

    def test_latest_release_returns_only_new_valid_assets(self):
        assets = [
            {
                "name": name,
                "browser_download_url": (
                    f"https://github.com/{GITHUB_REPOSITORY}/releases/download/v1.0.1/{name}"
                ),
            }
            for name in (INSTALLER_NAME, f"{INSTALLER_NAME}.sha256")
        ]
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({
            "tag_name": "v1.0.1",
            "assets": assets,
        }).encode("utf-8")
        with patch("updater._open_github_url", return_value=response):
            update = get_latest_update("1.0.0")
            self.assertIsNone(get_latest_update("1.0.1"))

        self.assertEqual(update["version"], "1.0.1")
        self.assertTrue(update["installer_url"].endswith(INSTALLER_NAME))

    def test_missing_first_release_is_not_treated_as_an_update_error(self):
        missing_release = HTTPError(
            "https://api.github.com/releases/latest",
            404,
            "Not Found",
            {},
            None,
        )
        with patch("updater._open_github_url", side_effect=missing_release):
            self.assertIsNone(get_latest_update("1.1.0"))

    def test_downloaded_installer_must_match_published_checksum(self):
        installer_data = b"trusted installer bytes"
        digest = hashlib.sha256(installer_data).hexdigest()

        def fake_download(_url, destination, _max_size, _progress=None):
            if destination.name == INSTALLER_NAME:
                destination.write_bytes(installer_data)
                return digest
            destination.write_text(digest, encoding="ascii")
            return "sidecar"

        with patch("updater._download_file", side_effect=fake_download):
            installer = download_verified_installer({
                "installer_url": "installer-url",
                "checksum_url": "checksum-url",
            })
        try:
            self.assertEqual(installer.read_bytes(), installer_data)
        finally:
            shutil.rmtree(installer.parent)

    def test_rejects_installer_with_mismatched_checksum(self):
        installer_data = b"unexpected installer bytes"

        def fake_download(_url, destination, _max_size, _progress=None):
            if destination.name == INSTALLER_NAME:
                destination.write_bytes(installer_data)
                return hashlib.sha256(installer_data).hexdigest()
            destination.write_text("0" * 64, encoding="ascii")
            return "sidecar"

        with patch("updater._download_file", side_effect=fake_download):
            with self.assertRaisesRegex(RuntimeError, "SHA-256 değeri eşleşmedi"):
                download_verified_installer({
                    "installer_url": "installer-url",
                    "checksum_url": "checksum-url",
                })


if __name__ == "__main__":
    unittest.main()
