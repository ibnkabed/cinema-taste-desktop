"""The user's records in one JSON file: one lock, atomic writes, and a damaged file is set aside rather than lost."""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from datetime import date
from pathlib import Path

from .engine import LOVED, SHELVES
from .errors import UserError

log = logging.getLogger("ct.store")
ID = re.compile(r"tt\d{7,10}")
REGION = re.compile(r"[A-Z]{2}")


def empty() -> dict:
    return {"format": 1,
            "shelf": {},        # id -> {"shelf", "rating", "on"}: what was judged
            "pool": {},         # id -> day: not watched, and offered by its fit
            "watch": {},        # id -> day: put in the watch list by hand, whatever its fit
            "want": {},         # id -> day
            "forward": {},      # id -> {"on", "from"}
            "facts": {},        # id -> OMDb's answer, or what an imported file says
            "shown": {},        # id -> what TMDb says, for the cards alone
            "new": {"at": "", "out": [], "soon": []},
            "settings": {"lang": "en", "region": "US"}}


def clean(saved) -> dict:
    """Only what can be read: one bad record does not take the others with it."""
    data = empty()
    if not isinstance(saved, dict) or saved.get("format") != 1:
        raise ValueError("another format")
    dicts = lambda name: {i: v for i, v in (saved.get(name) or {}).items() if ID.fullmatch(str(i))} if isinstance(saved.get(name), dict) else {}
    for i, v in dicts("shelf").items():
        if isinstance(v, dict) and v.get("shelf") in SHELVES:
            rating = v.get("rating")
            data["shelf"][i] = {"shelf": v["shelf"], "rating": rating if isinstance(rating, int) and 1 <= rating <= 10 and v["shelf"] == LOVED else None,
                                "on": str(v.get("on") or "")[:10]}
    for name in ("pool", "watch", "want"):
        data[name] = {i: str(v)[:10] for i, v in dicts(name).items()}
    data["forward"] = {i: {"on": str(v.get("on") or "")[:10], "from": str(v.get("from") or "")[:20]} for i, v in dicts("forward").items() if isinstance(v, dict)}
    for name in ("facts", "shown"):
        data[name] = {i: v for i, v in dicts(name).items() if isinstance(v, dict)}
    new = saved.get("new")
    if isinstance(new, dict) and all(isinstance(new.get(k), list) for k in ("out", "soon")):
        data["new"] = {"at": str(new.get("at") or ""), **{k: [i for i in new[k] if ID.fullmatch(str(i))] for k in ("out", "soon")}}
    settings = saved.get("settings") or {}
    if settings.get("lang") in ("en", "ar"):
        data["settings"]["lang"] = settings["lang"]
    if REGION.fullmatch(str(settings.get("region"))):
        data["settings"]["region"] = settings["region"]
    return data


class Store:
    def __init__(self, folder: Path):
        self.path, self.lock = folder / "library.json", threading.RLock()
        try:
            self.data = clean(json.loads(self.path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            self.data = empty()
        except (OSError, ValueError, TypeError, AttributeError):
            log.exception("the library file cannot be read; it is set aside")
            try:
                self.path.replace(self.path.with_name(f"library-unreadable-{int(time.time())}.json"))
            except OSError:
                pass
            self.data = empty()

    def save(self) -> None:
        with self.lock:
            part = self.path.with_suffix(".part")
            part.write_text(json.dumps(self.data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            for wait in (0, .1, .4, 1):         # an antivirus may hold the file for a moment
                time.sleep(wait)
                try:
                    os.replace(part, self.path)
                    return
                except PermissionError:
                    continue
            raise UserError("disk")

    def export(self) -> dict:
        """Everything of the user's but the keys, which are not in this file, and what TMDb says, which is fetched again."""
        with self.lock:
            return {"app": "Cinema Taste Desktop", "on": date.today().isoformat(), **{k: v for k, v in self.data.items() if k not in ("shown", "new")}}

    def replace(self, saved) -> None:
        try:
            data = clean(saved)
        except (ValueError, TypeError, AttributeError):
            raise UserError("bad_file") from None
        with self.lock:
            self.data = data
            self.save()
