"""The page in a normal window of the computer, the same on Windows and on a Mac. Closing it closes the app."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from .paths import DATA, ROOT, TITLE

log = logging.getLogger("ct.window")
SIZE, LEAST = (1440, 900), (1020, 640)


class Window:
    def __init__(self, url: str, system):
        self.url, self.system, self.window = url, system, None

    def show(self) -> None:
        if self.window:
            self.system.bring_forward(self.window)

    def quit(self) -> None:
        if self.window:
            self.window.destroy()

    def save_file(self, name: str, content: dict) -> bool:
        """Asks where to save, and says whether it was saved."""
        import webview
        picked = self.window.create_file_dialog(webview.FileDialog.SAVE, save_filename=name, file_types=("Cinema Taste (*.json)",)) if self.window else None
        if not picked:
            return False
        Path(picked if isinstance(picked, str) else picked[0]).write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
        return True

    def run(self, after=None) -> None:
        import webview
        webview.settings["ALLOW_DOWNLOADS"] = False
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        width, height = SIZE
        if webview.screens:
            width, height = min(width, webview.screens[0].width), min(height, webview.screens[0].height - 80)
        self.window = webview.create_window(TITLE, self.url, width=width, height=height, min_size=(min(LEAST[0], width), min(LEAST[1], height)),
                                            background_color="#050b18", text_select=True)
        self.window.events.shown += lambda: self.system.shown(self.window)
        webview.start(after, gui=self.system.GUI, private_mode=False, storage_path=str(DATA / "webview"), icon=str(ROOT / "assets" / "app.ico"))
