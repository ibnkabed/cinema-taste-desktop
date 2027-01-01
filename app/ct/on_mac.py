"""What is particular to a Mac: one running copy, the dark title bar and the window's picture."""
from __future__ import annotations

import fcntl

from .paths import DATA

GUI = None                     # WebKit, the only one there


class OneCopy:
    """One copy for each data folder. Opening the app again from the Finder or the Dock shows its window by itself."""

    def __init__(self):
        self.lock = open(DATA / "running.lock", "w")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.first = True
        except OSError:
            self.first = False


def prepare() -> bool:
    return True


def shown(window) -> None:
    from AppKit import NSApp, NSAppearance
    from PyObjCTools import AppHelper
    AppHelper.callAfter(lambda: NSApp().setAppearance_(NSAppearance.appearanceNamed_("NSAppearanceNameDarkAqua")))


def bring_forward(window) -> None:
    window.restore()
    window.show()


def picture(window, path: str) -> None:
    """The page as WebKit draws it, for the build's check: a cloud Mac's own screenshots show no windows."""
    from AppKit import NSBitmapImageRep
    from PyObjCTools import AppHelper
    from webview.platforms.cocoa import BrowserView

    def save(image, _error):
        if image:
            rep = NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation())
            rep.representationUsingType_properties_(4, None).writeToFile_atomically_(path, True)          # 4: PNG
    AppHelper.callAfter(lambda: BrowserView.instances[window.uid].webview.takeSnapshotWithConfiguration_completionHandler_(None, save))
