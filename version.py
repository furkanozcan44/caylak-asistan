import sys
from pathlib import Path


VERSION_FILE = (
    Path(sys._MEIPASS) / "app_version.txt"
    if getattr(sys, "frozen", False)
    else Path(__file__).with_name("app_version.txt")
)
APP_VERSION = VERSION_FILE.read_text(encoding="ascii").strip()
