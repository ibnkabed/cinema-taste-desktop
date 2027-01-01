"""What both computers share when starting: the log, the local server and the running copy's address."""
from __future__ import annotations

import json
import logging
import os
import secrets
import sys
import threading
import urllib.request
from logging.handlers import RotatingFileHandler

from .paths import DATA, LOGS, STATIC, VERSION

SESSION = DATA / "session.json"
PREFERRED_PORT = 47826


def setup_logging() -> None:
    handler = RotatingFileHandler(LOGS / "cinema-taste-desktop.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("pywebview").setLevel(logging.WARNING)


def tell_running_copy(command: str) -> bool:
    """Asks the copy already running to show its window or to close."""
    try:
        session = json.loads(SESSION.read_text(encoding="utf-8"))
        request = urllib.request.Request(f"http://127.0.0.1:{int(session['port'])}/api/{command}", data=b"{}", method="POST",
                                         headers={"x-ct": str(session["secret"]), "Content-Type": "application/json"})
        urllib.request.urlopen(request, timeout=5).close()        # noqa: S310 - this computer
        return True
    except Exception:  # noqa: BLE001
        return False


class Local:
    """The service and its local server, running until stop()."""

    def __init__(self):
        from .server import build
        from .service import Service
        from .store import Store
        self.secret = secrets.token_urlsafe(24)
        self.service = Service(Store(DATA))
        try:
            self.server = build(self.service, self.secret, PREFERRED_PORT)
        except OSError:                 # another program has the port
            self.server = build(self.service, self.secret, 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, name="server", daemon=True).start()
        SESSION.write_text(json.dumps({"port": self.port, "secret": self.secret}), encoding="utf-8")
        if os.name == "posix":
            os.chmod(SESSION, 0o600)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def stop(self) -> None:
        self.service.stop()
        self.server.shutdown()
        self.server.server_close()
        SESSION.unlink(missing_ok=True)


def selftest() -> int:
    """Learns a taste from invented answers and reaches the two services, with the parts inside the built app."""
    import importlib
    import tempfile
    from pathlib import Path
    result = {"ok": True, "version": VERSION}
    try:
        for name in ("webview", "keyring", "webview.platforms.cocoa" if sys.platform == "darwin" else "webview.platforms.edgechromium",
                     *(("certifi",) if sys.platform == "darwin" else ())):
            importlib.import_module(name)
        for name in ("index.html", "cinema.js", "cinema.css", "fonts/cairo-arabic.woff2"):
            assert (STATIC / name).exists(), f"{name} is missing"
        from . import keys
        from .engine import KNOWN
        from .errors import UserError
        from .service import Service
        from .store import Store
        with tempfile.TemporaryDirectory() as folder:
            s = Service(Store(Path(folder)), background=False)
            for i, o in list(KNOWN.items())[:60]:
                s._put(i, "loved" if "Crime" in o["Genre"] else "disliked", None)
            told = s.do_answer({"id": list(KNOWN)[70], "answer": "unseen"})
            assert told["engine"]["ready"] and told["engine"]["scored"] >= 500, told["engine"]
            result["scored"] = told["engine"]["scored"]
            if "--online" in sys.argv:          # the certificates inside the app are good: the services answer, and refuse the key
                for provider in ("omdb", "tmdb"):
                    try:
                        s.do_link({"provider": provider, "key": "0000000a"})
                        raise AssertionError(f"{provider} accepted a false key")
                    except UserError as error:
                        assert error.code == "bad_key", f"{provider}: {error.code}"
                result["online"] = True
        keys.put("selftest", "a word")           # the system's own vault keeps and forgets
        assert keys.get("selftest") == "a word", "the vault did not keep a key"
        keys.put("selftest", None)
        assert not keys.get("selftest"), "the vault did not forget a key"
        result["keys"] = keys.backend()
    except Exception as error:  # noqa: BLE001
        import traceback
        result = {"ok": False, "error": f"{error.__class__.__name__}: {error}", "trace": traceback.format_exc()[-1500:]}
    (DATA / "selftest.json").write_text(json.dumps(result), encoding="utf-8")
    return 0 if result["ok"] else 1
