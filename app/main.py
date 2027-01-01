"""Cinema Taste Desktop, for Windows and Mac: a normal window over a local server, in one process.

A second start only shows the window of the copy already running. Nothing starts with the computer and nothing stays beside
the clock: closing the window closes the app.
    --quit               closes the running copy
    --selftest           checks a build without a window (ct/run.py)
    --check <folder>     opens the window and uses it (ct/check.py)
CINEMA_TASTE_DATA is another data folder, for trials: nothing is then read or written in the user's own.
"""
from __future__ import annotations

import os
import sys

from ct import paths, run


def main(argv: list[str]) -> int:
    paths.ensure()
    if "--selftest" in argv:
        return run.selftest()
    if "--quit" in argv:
        return 0 if run.tell_running_copy("quit") else 1
    if sys.platform == "darwin":
        from ct import on_mac as system
    else:
        from ct import on_windows as system
    copy = system.OneCopy()
    if not copy.first:
        run.tell_running_copy("show")
        return 0
    run.setup_logging()
    if not system.prepare():
        return 1
    from ct.window import Window
    local = run.Local()
    window = local.service.window = Window(local.url, system)
    after = None
    if "--check" in argv:
        from ct import check
        target = argv[argv.index("--check") + 1]
        after = lambda: check.run(window, target)  # noqa: E731
    try:
        window.run(after)
    finally:
        local.stop()
    with local.service.lock:            # nothing is being written; a request still waiting for its answer holds nobody
        sys.stdout and sys.stdout.flush()
        os._exit(0)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
