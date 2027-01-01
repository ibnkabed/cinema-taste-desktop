"""What is particular to Windows: one running copy, the dark title bar, the window's place and its picture."""
from __future__ import annotations

import ctypes
import hashlib
import logging
import os

from .paths import APP_ID, DATA, TITLE

GUI = "edgechromium"
log = logging.getLogger("ct.window")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateMutexW.restype = ctypes.c_void_p


class OneCopy:
    """One copy for each data folder."""

    def __init__(self):
        name = f"Local\\{APP_ID}.{hashlib.sha256(os.path.normcase(str(DATA)).encode()).hexdigest()[:12]}"
        self.mutex = kernel32.CreateMutexW(None, False, name)
        self.first = ctypes.get_last_error() != 183          # ERROR_ALREADY_EXISTS
        if not self.first:
            ctypes.windll.user32.AllowSetForegroundWindow(-1)


def prepare() -> bool:
    """False when this Windows has no WebView2, the part that draws the window; the user is told where to get it."""
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    from webview.platforms import winforms
    if winforms.renderer == "edgechromium":
        return True
    ctypes.windll.user32.MessageBoxW(None, f"{TITLE} needs Microsoft Edge WebView2 Runtime, which this computer does not have.\n\n"
                                     "Get it free from Microsoft, then open the app again:\nhttps://go.microsoft.com/fwlink/p/?LinkId=2124703", TITLE, 0x30)
    return False


def _on_window(window, work) -> None:
    from System import Action
    native = window.native
    if native is not None:
        native.Invoke(Action(lambda: work(native)))


def shown(window) -> None:
    """A dark title bar over the dark page, and no part of the window under the taskbar."""
    def arrange(native):
        from System.Drawing import Rectangle
        from System.Windows.Forms import Screen
        native.is_dark_theme = lambda: True
        native.update_title_bar_theme()
        room, now = Screen.FromControl(native).WorkingArea, native.Bounds
        width, height = min(now.Width, room.Width), min(now.Height, room.Height)
        native.Bounds = Rectangle(max(room.X, min(now.X, room.Right - width)), max(room.Y, min(now.Y, room.Bottom - height)), width, height)
    try:
        _on_window(window, arrange)
    except Exception:  # noqa: BLE001
        log.exception("the window's place")


def bring_forward(window) -> None:
    def front(native):
        from System.Windows.Forms import FormWindowState
        if native.WindowState == FormWindowState.Minimized:
            native.WindowState = FormWindowState.Normal
        native.Activate()
        ctypes.windll.user32.SetForegroundWindow(native.Handle.ToInt32())
    _on_window(window, front)


def picture(window, path: str) -> None:
    """The window as Windows draws it, its title bar included, for the build's check."""
    def draw(native):
        from System.Drawing import Bitmap, Graphics, Point
        from System.Drawing.Imaging import ImageFormat
        image = Bitmap(native.Width, native.Height)
        canvas = Graphics.FromImage(image)
        canvas.CopyFromScreen(native.Location, Point(0, 0), native.Size)
        canvas.Dispose()
        image.Save(path, ImageFormat.Png)
    _on_window(window, draw)
