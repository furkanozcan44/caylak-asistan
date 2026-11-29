import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener


GITHUB_REPOSITORY = "furkanozcan44/caylak-asistan"
GITHUB_API_URL = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/latest"
INSTALLER_NAME = "Caylak-Kurulum.exe"
MAX_INSTALLER_SIZE = 500 * 1024 * 1024
VERSION_PATTERN = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
ALLOWED_GITHUB_HOSTS = {
    "api.github.com",
    "github.com",
    "release-assets.githubusercontent.com",
    "objects.githubusercontent.com",
}
_UPDATE_RUNNER_SCRIPT = r"""
param(
    [Parameter(Mandatory = $true)][string]$Installer,
    [Parameter(Mandatory = $true)][string]$InstallDirectory,
    [Parameter(Mandatory = $true)][string]$Application,
    [Parameter(Mandatory = $true)][int]$ParentProcessId
)

$ErrorActionPreference = 'Stop'
$logPath = Join-Path $env:APPDATA 'Caylak\update.log'
$logDirectory = Split-Path -Parent $logPath
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
Add-Content -Path $logPath -Value "$(Get-Date -Format o) Update helper started."

try {
    $deadline = [DateTime]::UtcNow.AddSeconds(60)
    while (Get-Process -Id $ParentProcessId -ErrorAction SilentlyContinue) {
        if ([DateTime]::UtcNow -ge $deadline) {
            throw 'Timed out waiting for Çaylak to close.'
        }
        Start-Sleep -Milliseconds 200
    }
    Add-Content -Path $logPath -Value "$(Get-Date -Format o) Çaylak closed; starting installer."

    $arguments = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /DIR="' + $InstallDirectory + '"'
    $setup = Start-Process -FilePath $Installer -ArgumentList $arguments `
        -WorkingDirectory $InstallDirectory -PassThru -Wait
    if ($setup.ExitCode -ne 0) {
        throw "Installer exited with code $($setup.ExitCode)."
    }
    Add-Content -Path $logPath -Value "$(Get-Date -Format o) Installer completed successfully."
    if (-not (Test-Path -LiteralPath $Application)) {
        throw 'Çaylak.exe was not found after installation.'
    }

    Start-Process -FilePath $Application -WorkingDirectory $InstallDirectory
    Add-Content -Path $logPath -Value "$(Get-Date -Format o) Çaylak restarted."
    Remove-Item -LiteralPath (Split-Path -Parent $Installer) -Recurse -Force `
        -ErrorAction SilentlyContinue
}
catch {
    $message = $_.Exception.Message
    Add-Content -Path $logPath -Value "$(Get-Date -Format o) Update failed: $message"
    try {
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.MessageBox]::Show(
            "Update failed: $message`nDetails: $logPath",
            'Çaylak update',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Error
        ) | Out-Null
    }
    catch {
        Write-Error $message
    }
    if (Test-Path -LiteralPath $Application) {
        Start-Process -FilePath $Application -WorkingDirectory $InstallDirectory
    }
}
"""


def parse_version(version):
    match = VERSION_PATTERN.fullmatch(version.strip())
    if not match:
        raise ValueError(f"Geçersiz sürüm numarası: {version}")
    return tuple(int(part) for part in match.groups())


def _validate_github_url(url, release_asset=False, asset_name=None, tag=None):
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in ALLOWED_GITHUB_HOSTS
        or parsed.username
        or parsed.password
    ):
        raise RuntimeError("Güncelleme bağlantısı güvenli bir GitHub adresi değil.")
    if release_asset:
        expected_path = (
            f"/{GITHUB_REPOSITORY}/releases/download/{tag}/{asset_name}"
        )
        if parsed.hostname != "github.com" or unquote(parsed.path) != expected_path:
            raise RuntimeError("Güncelleme dosyası beklenen GitHub deposundan değil.")
    return url


class GitHubRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_github_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_github_url(url, timeout):
    _validate_github_url(url)
    request = Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Caylak-Desktop-Updater",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    return build_opener(GitHubRedirectHandler()).open(request, timeout=timeout)


def get_latest_update(current_version):
    current = parse_version(current_version)
    try:
        with _open_github_url(GITHUB_API_URL, timeout=8) as response:
            release = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise RuntimeError(
            f"GitHub güncelleme denetimi başarısız oldu (HTTP {exc.code})."
        ) from exc
    except (URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Güncellemeler denetlenemedi: {exc}") from exc

    if not isinstance(release, dict):
        raise RuntimeError("GitHub geçerli bir sürüm bilgisi döndürmedi.")
    tag = release.get("tag_name")
    if not isinstance(tag, str):
        raise RuntimeError("GitHub sürüm bilgisinde etiket bulunamadı.")
    try:
        latest = parse_version(tag)
    except ValueError as exc:
        raise RuntimeError("GitHub'daki sürüm etiketi geçerli değil.") from exc
    if latest <= current:
        return None

    assets = release.get("assets")
    if not isinstance(assets, list):
        raise RuntimeError("GitHub sürümünde indirilebilir dosyalar bulunamadı.")
    expected_assets = {
        INSTALLER_NAME: None,
        f"{INSTALLER_NAME}.sha256": None,
    }
    for asset in assets:
        if not isinstance(asset, dict) or asset.get("name") not in expected_assets:
            continue
        url = asset.get("browser_download_url")
        if not isinstance(url, str):
            continue
        expected_assets[asset["name"]] = _validate_github_url(
            url,
            release_asset=True,
            asset_name=asset["name"],
            tag=tag,
        )
    if any(url is None for url in expected_assets.values()):
        raise RuntimeError(
            "GitHub sürümünde kurulum dosyası veya SHA-256 doğrulama dosyası eksik."
        )
    return {
        "version": tag.lstrip("v"),
        "tag": tag,
        "installer_url": expected_assets[INSTALLER_NAME],
        "checksum_url": expected_assets[f"{INSTALLER_NAME}.sha256"],
    }


def _download_file(url, destination, max_size, progress=None):
    size = 0
    digest = hashlib.sha256()
    with _open_github_url(url, timeout=30) as response:
        content_length = response.headers.get("Content-Length")
        expected_size = None
        if content_length:
            try:
                expected_size = int(content_length)
            except ValueError as exc:
                raise RuntimeError("Güncelleme dosyasının boyut bilgisi geçersiz.") from exc
            if expected_size < 0 or expected_size > max_size:
                raise RuntimeError("Güncelleme dosyası izin verilen boyutu aşıyor.")
        with destination.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_size:
                    raise RuntimeError("Güncelleme dosyası izin verilen boyutu aşıyor.")
                output.write(chunk)
                digest.update(chunk)
                if progress and expected_size:
                    progress(min(size * 100 // expected_size, 100))
    if size == 0:
        raise RuntimeError("İndirilen güncelleme dosyası boş.")
    if expected_size is not None and size != expected_size:
        raise RuntimeError("Güncelleme dosyası eksik indirildi.")
    return digest.hexdigest()


def download_verified_installer(release, progress=None):
    update_dir = Path(tempfile.mkdtemp(prefix="caylak-update-"))
    installer_path = update_dir / INSTALLER_NAME
    checksum_path = update_dir / f"{INSTALLER_NAME}.sha256"
    try:
        actual_digest = _download_file(
            release["installer_url"],
            installer_path,
            MAX_INSTALLER_SIZE,
            progress,
        )
        _download_file(release["checksum_url"], checksum_path, 1024)
        checksum_parts = checksum_path.read_text(encoding="ascii").split()
        if not checksum_parts or not re.fullmatch(r"[0-9a-fA-F]{64}", checksum_parts[0]):
            raise RuntimeError("Güncelleme SHA-256 doğrulama dosyası geçersiz.")
        if actual_digest.casefold() != checksum_parts[0].casefold():
            raise RuntimeError("İndirilen güncelleme dosyasının SHA-256 değeri eşleşmedi.")
        return installer_path
    except (OSError, UnicodeError, KeyError) as exc:
        shutil.rmtree(update_dir, ignore_errors=True)
        raise RuntimeError(f"Güncelleme dosyası hazırlanamadı: {exc}") from exc
    except RuntimeError:
        shutil.rmtree(update_dir, ignore_errors=True)
        raise


def launch_update_helper(installer_path, install_directory, application_path, parent_pid):
    powershell = shutil.which("powershell.exe")
    if powershell is None:
        powershell = str(
            Path(os.environ.get("SystemRoot", r"C:\Windows"))
            / "System32"
            / "WindowsPowerShell"
            / "v1.0"
            / "powershell.exe"
        )
    if not Path(powershell).is_file():
        raise RuntimeError("Windows PowerShell bulunamadı; güncelleme başlatılamadı.")

    installer_path = Path(installer_path).resolve()
    install_directory = Path(install_directory).resolve()
    application_path = Path(application_path).resolve()
    if not installer_path.is_file():
        raise RuntimeError(f"İndirilen kurulum dosyası bulunamadı: {installer_path}")
    if not install_directory.is_dir():
        raise RuntimeError(f"Çaylak kurulum klasörü bulunamadı: {install_directory}")

    helper_script = installer_path.with_name("update_runner.ps1")
    try:
        helper_script.write_text(_UPDATE_RUNNER_SCRIPT, encoding="utf-8-sig")
    except OSError as exc:
        raise RuntimeError(f"Güncelleme yardımcısı hazırlanamadı: {exc}") from exc

    environment = {
        key: os.environ[key]
        for key in (
            "SystemRoot",
            "WINDIR",
            "TEMP",
            "TMP",
            "APPDATA",
            "LOCALAPPDATA",
            "USERPROFILE",
            "PATH",
            "PSModulePath",
            "GEMINI_API_KEY",
            "GEMINI_MODEL",
        )
        if key in os.environ
    }
    try:
        subprocess.Popen(
            [
                powershell,
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                str(helper_script),
                str(installer_path),
                str(install_directory),
                str(application_path),
                str(parent_pid),
            ],
            cwd=str(install_directory),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=environment,
            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0),
        )
    except OSError as exc:
        raise RuntimeError(f"Güncelleme yardımcısı başlatılamadı: {exc}") from exc
