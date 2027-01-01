"""Where Cinema Taste Desktop keeps its files.

Program files sit beside the code, or inside the bundle when frozen. The user's data lives in
%LOCALAPPDATA%\\Cinema Taste Desktop, or ~/Library/Application Support/Cinema Taste Desktop on a Mac. The OMDb and TMDb keys
are never written here: they are in Windows Credential Manager or the macOS Keychain.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME, TITLE = "Cinema Taste Desktop", "Cinema Taste"
VERSION = "1.0.0"
APP_ID = "IbnKabed.CinemaTasteDesktop"
REPO = "https://github.com/ibnkabed/cinema-taste-desktop"
SYSTEM = "mac" if sys.platform == "darwin" else "windows"

ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
_HOME = Path.home() / "Library" / "Application Support" if sys.platform == "darwin" else Path(os.environ.get("LOCALAPPDATA", Path.home()))
DATA = Path(os.environ.get("CINEMA_TASTE_DATA") or (_HOME / APP_NAME))
LOGS = DATA / "logs"
STATIC = ROOT / "static"


def support(lang: str) -> str:
    """The support page, told which app, version and system it is opened from. Nothing else is sent."""
    return f"https://ibnkabed-support.pages.dev/?app=cinema-taste-desktop&v={VERSION}&os={SYSTEM}&lang={lang}"


def ensure() -> None:
    for folder in (DATA, LOGS):
        folder.mkdir(parents=True, exist_ok=True)
