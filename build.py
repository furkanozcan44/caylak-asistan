from pathlib import Path
import os
import re
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
WORK = ROOT / "build" / "work"
SPEC = ROOT / "build" / "spec"
EXECUTABLE = DIST / "Çaylak.exe"
INSTALLER_DIR = ROOT / "installer"
INSTALLER = INSTALLER_DIR / "Çaylak-Kurulum.exe"
VERSION_FILE = ROOT / "app_version.txt"
BUNDLED_VERSION_FILE = ROOT / "build" / "app_version.txt"
ICON_FILE = ROOT / "assets" / "caylak.ico"


def get_build_version():
    version = os.getenv("CHAYLAK_VERSION")
    if not version:
        version = VERSION_FILE.read_text(encoding="ascii").strip()
    version = version.strip()
    if version.startswith("v"):
        version = version[1:]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit(f"Geçersiz uygulama sürümü: {version}")
    return version


def find_inno_compiler():
    candidates = [
        shutil.which("ISCC.exe"),
        Path(os.getenv("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(os.getenv("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Inno Setup 6"
        / "ISCC.exe",
        Path(os.getenv("ProgramFiles", r"C:\Program Files")) / "Inno Setup 6" / "ISCC.exe",
    ]
    return next(
        (Path(candidate) for candidate in candidates if candidate and Path(candidate).is_file()),
        None,
    )


def main():
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Paketleme için Python 3.12 gereklidir.")

    for directory in (DIST, WORK, SPEC, INSTALLER_DIR):
        directory.mkdir(parents=True, exist_ok=True)

    version = get_build_version()
    if not ICON_FILE.is_file():
        raise SystemExit(f"Uygulama simgesi bulunamadı: {ICON_FILE}")
    BUNDLED_VERSION_FILE.write_text(version, encoding="ascii")

    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "-r",
            str(ROOT / "requirements-build.txt"),
        ],
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--windowed",
            "--name",
            "Çaylak",
            "--icon",
            str(ICON_FILE),
            "--distpath",
            str(DIST),
            "--workpath",
            str(WORK),
            "--specpath",
            str(SPEC),
            "--add-data",
            f"{BUNDLED_VERSION_FILE};.",
            "--add-data",
            f"{ICON_FILE};.",
            str(ROOT / "app.py"),
        ],
        check=True,
    )
    if not EXECUTABLE.is_file():
        raise SystemExit(f"Paketleme başarısız; dosya bulunamadı: {EXECUTABLE}")

    compiler = find_inno_compiler()
    if compiler is None:
        raise SystemExit(
            "Inno Setup 6 ISCC.exe bulunamadı. "
            "Inno Setup kurup yeniden deneyin."
        )
    subprocess.run(
        [
            str(compiler),
            f"/DAppVersion={version}",
            str(ROOT / "installer.iss"),
        ],
        cwd=ROOT,
        check=True,
    )
    if not INSTALLER.is_file():
        raise SystemExit(f"Kurulum dosyası oluşturulamadı: {INSTALLER}")
    print(f"Uygulama: {EXECUTABLE}")
    print(f"Kurulum: {INSTALLER}")


if __name__ == "__main__":
    main()
