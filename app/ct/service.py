"""Everything the page asks for. The engine learns again after every change, in the background, and the page sees it arrive."""
from __future__ import annotations

import csv
import io
import logging
import math
import re
import secrets
import threading
import time
import webbrowser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

from . import keys, paths, web
from .anticipation import SINCE, Anticipation, shown, signs
from .engine import BELOW, DISLIKED, IGNORED, KNOWN, LOVED, OKAY, ROUGH, SHELVES, SURE, Fit, listed, number
from .errors import UserError
from .store import ID, REGION, Store, empty

log = logging.getLogger("ct.service")
WATCH_FROM = 60             # an unwatched title is offered in the watch list from this fit on, and waits in the archive below it
ANSWERS = (LOVED, OKAY, BELOW, DISLIKED)
OPENS = ("www.imdb.com", "www.omdbapi.com", "www.themoviedb.org", "www.justwatch.com", "ibnkabed-support.pages.dev", "github.com", "creativecommons.org")
FILM_TYPES, SERIES_TYPES = ("movie", "tvmovie", "film"), ("tvseries", "tvminiseries", "series")


def today() -> str:
    return date.today().isoformat()


def older(day: str, days: int) -> bool:
    try:
        return date.fromisoformat(str(day)[:10]) < date.today() - timedelta(days)
    except ValueError:
        return True


def whole(value) -> int | None:
    n = number(value)
    return None if math.isnan(n) else int(n)


class Service:
    def __init__(self, store: Store, background: bool = True):
        self.store, self.window = store, None
        self.lock = store.lock
        self.fit, self.ahead = Fit({}, {}), None
        self.looked: dict[str, dict] = {}       # looked up and not kept: gone when the app closes
        self.batches: dict[str, list] = {}
        self.reasons: dict[str, dict] = {}
        self.version, self.learning, self.scanning = 1, False, False
        self.refused: dict[str, str] = {}       # provider -> why it stopped answering
        self.asked, self.stopped = {}, False
        self._learn_now, self._fetch_now = threading.Event(), threading.Event()
        self.background = background
        if background:
            self._learn_now.set()
            threading.Thread(target=self._keep_learning, name="learning", daemon=True).start()
            threading.Thread(target=self._keep_fetching, name="fetching", daemon=True).start()
        else:
            self.learn()

    def stop(self) -> None:
        self.stopped = True
        self._learn_now.set()
        self._fetch_now.set()

    # -------------------------------------------------------------------------------------------------------- learning

    def learn(self) -> None:
        with self.lock:
            d = self.store.data
            facts = {**d["facts"], **self.looked}
            library = {i: dict(m) for i, m in d["shelf"].items()}
            marks = dict.fromkeys(d["forward"], "forward")
        fit = Fit(facts, library)
        ahead = Anticipation({**KNOWN, **facts}, library, marks)
        with self.lock:
            self.fit, self.ahead = fit, ahead
            self.reasons = {}
            self.version += 1

    def _keep_learning(self) -> None:
        while not self.stopped:
            self._learn_now.wait()
            while self._learn_now.is_set() and not self.stopped:       # quick answers one after the other are learned together
                self._learn_now.clear()
                time.sleep(1.2)
            if self.stopped:
                return
            self.learning = True
            try:
                self.learn()
            except Exception:  # noqa: BLE001
                log.exception("learning")
            self.learning = self._learn_now.is_set()

    def changed(self, learn: bool = True) -> dict:
        self.store.save()
        self.version += 1
        if learn:
            if self.background:
                self.learning = True
                self._learn_now.set()
            else:
                self.learn()
        self._fetch_now.set()
        return self.do_state({})

    # -------------------------------------------------------------------------------------------------------- fetching

    def linked(self, provider: str) -> bool:
        return bool(keys.get(provider))

    def _wants_facts(self) -> list[str]:
        """Titles the user has to do with whose story is not here yet. Judged titles too old for the anticipation wait for nothing."""
        with self.lock:
            d = self.store.data
            return self._facts_missing(d)

    def _facts_missing(self, d: dict) -> list[str]:
        ids = [*d["watch"], *d["want"], *d["forward"], *(i for i, m in d["shelf"].items() if i not in KNOWN or (number(KNOWN[i]["Year"]) >= SINCE))]
        return [i for i in dict.fromkeys(ids) if not (d["facts"].get(i) or {}).get("at") and self.asked.get(("omdb", i), 0) < time.time() - 86400]

    def _wants_shown(self) -> list[str]:
        with self.lock:
            return self._shown_missing(self.store.data, time.time())

    def _shown_missing(self, d: dict, now: float) -> list[str]:
        near = {*d["want"], *(i for i, m in d["shelf"].items() if m["shelf"] in (LOVED, OKAY) and self.kind(i) == "series")}
        ids = [*d["want"], *d["watch"], *d["pool"], *d["shelf"], *d["forward"], *KNOWN]
        return [i for i in dict.fromkeys(ids) if older((d["shown"].get(i) or {}).get("at", ""), 3 if i in near else 60)
                and self.asked.get(("tmdb", i), 0) < now - 86400]

    def _keep_fetching(self) -> None:
        while not self.stopped:
            busy = False
            try:
                if self.linked("omdb") and "omdb" not in self.refused:
                    busy |= self._batch("omdb", self._wants_facts()[:12], self._get_facts, 3)
                if self.linked("tmdb") and "tmdb" not in self.refused:
                    busy |= self._batch("tmdb", self._wants_shown()[:32], self._get_shown, 6)
                    at = self.store.data["new"]["at"]
                    if not busy and self.linked("omdb") and "omdb" not in self.refused and older(at, 0) and self.asked.get("scan", 0) < time.time() - 21600:
                        self.scan()
            except Exception:  # noqa: BLE001
                log.exception("fetching")
                busy = False
                self._fetch_now.wait(60)
            if not busy:
                self._fetch_now.wait(1800)
                self._fetch_now.clear()
                for provider, why in list(self.refused.items()):
                    if why != "bad_key" and self.asked.get(("refused", provider), 0) < time.time() - 1700:
                        self.refused.pop(provider, None)

    def _batch(self, provider: str, ids: list[str], get, workers: int) -> bool:
        if not ids or self.stopped:
            return False

        def one(i: str) -> bool:
            if provider in self.refused or self.stopped:
                return False
            self.asked[provider, i] = time.time()
            try:
                get(i)
                return True
            except UserError as error:
                if error.code in ("limit", "bad_key", "offline", "service"):
                    self.asked.pop((provider, i), None)
                    self.refused[provider], self.asked["refused", provider] = error.code, time.time()
                return False
        with ThreadPoolExecutor(workers) as pool:
            done = list(pool.map(one, ids))
        if any(done):
            self.store.save()
            self.version += 1
            if provider == "omdb" and self.background:
                self._learn_now.set()
        return provider not in self.refused

    def _get_facts(self, i: str) -> None:
        told = {**web.facts(i), "at": today()}
        with self.lock:
            self.store.data["facts"][i] = told

    def _get_shown(self, i: str) -> None:
        with self.lock:
            old = self.store.data["shown"].get(i) or {}
        hit = old if old.get("tmdb") else web.find(i)
        known_only = i in KNOWN and i not in self.store.data["shelf"] and not self._kept(i)
        if not hit:
            told = {}
        elif known_only:                    # only asked about: its poster is enough
            told = dict(hit)
        else:
            told = web.details(hit["media"], hit["tmdb"], self.store.data["settings"]["region"])
        with self.lock:
            self.store.data["shown"][i] = {**told, "at": today()}

    def _kept(self, i: str) -> bool:
        d = self.store.data
        return any(i in d[name] for name in ("watch", "want", "forward", "pool"))

    def scan(self) -> None:
        """What is new and what is coming: TMDb names them, OMDb says what they are, the two engines say where each one goes."""
        if self.scanning:
            return
        self.scanning, self.asked["scan"] = True, time.time()
        self.version += 1
        try:
            region = self.store.data["settings"]["region"]
            numbers = web.new_numbers(region)
            lists: dict[str, list[str]] = {"out": [], "soon": []}

            def look(part: str, media: str, n: int) -> None:
                try:
                    told = web.details(media, n, region)
                    i = told.pop("imdb")
                    if not ID.fullmatch(i or ""):
                        return
                    have = self.store.data["facts"].get(i) or {}
                    if older(have.get("at", ""), 14) and "omdb" not in self.refused:
                        try:
                            got = {**web.facts(i), "at": today()}
                            with self.lock:
                                self.store.data["facts"][i] = got
                        except UserError as error:
                            if error.code != "not_found":
                                self.refused["omdb"], self.asked["refused", "omdb"] = error.code, time.time()
                    with self.lock:
                        self.store.data["shown"][i] = {**told, "at": today()}
                        lists[part].append(i)
                except UserError as error:
                    if error.code != "not_found":
                        raise
            with ThreadPoolExecutor(5) as pool:
                for work in [pool.submit(look, part, media, n) for part in lists for media, n in dict.fromkeys(numbers[part])]:
                    work.result()
            with self.lock:
                d = self.store.data
                for i in d["new"]["out"]:           # no longer new: it goes where its fit puts it
                    if i not in lists["out"] and i not in d["shelf"] and i not in d["watch"] and (d["facts"].get(i) or {}).get("at"):
                        d["pool"].setdefault(i, today())
                d["new"] = {"at": datetime.now().isoformat(timespec="minutes"), **{k: sorted(set(v)) for k, v in lists.items()}}
            self.store.save()
            self._learn_now.set() if self.background else self.learn()
        except UserError as error:
            provider = error.details.get("provider", "tmdb")
            self.refused[provider], self.asked["refused", provider] = error.code, time.time()
            raise
        finally:
            self.scanning = False
            self.version += 1

    # ----------------------------------------------------------------------------------------------------------- cards

    def facts(self, i: str) -> dict:
        return {**(KNOWN.get(i) or {}), **(self.store.data["facts"].get(i) or self.looked.get(i) or {})}

    def kind(self, i: str) -> str:
        o = self.facts(i)
        return o.get("Type") or ("series" if (self.store.data["shown"].get(i) or {}).get("media") == "tv" else "movie")

    def card(self, i: str) -> dict:
        d, o = self.store.data, self.facts(i)
        s = d["shown"].get(i) or {}
        fetched = "at" in o or "imdbRating" in o
        picture = s.get("poster")
        other = str(o.get("Poster") or "")
        mark = d["forward"].get(i)
        out = {"const": i, "title": o.get("Title") or s.get("title") or i, "year": str(o.get("Year") or s.get("date") or "")[:4], "type": self.kind(i),
               "genres": listed(o.get("Genre")) or s.get("genres") or [], "directors": listed(o.get("Director")), "runtime": whole(o.get("Runtime")),
               "imdb": None if math.isnan(number(o.get("imdbRating"))) else number(o.get("imdbRating")), "votes": whole(o.get("imdbVotes")) if fetched else None,
               "plot": o.get("Plot") or "", "poster": f"https://image.tmdb.org/t/p/w342{picture}" if picture else other if other.startswith("https://") else "",
               "score": self.fit.scores.get(i), "ahead": self.ahead.scores.get(i) if self.ahead else None,
               "want": i in d["want"], "forward": bool(mark)}
        for name in ("budget", "revenue", "where", "sold", "network", "ended", "whole", "season", "running", "aired", "episodes", "last", "next",
                     "nextSeason", "date", "media"):
            if s.get(name):
                out[name] = s[name]
        return out

    def why(self, i: str) -> dict:
        if i not in self.reasons:
            self.reasons[i] = self.fit.why(i)
        return self.reasons[i]

    def ready_to_watch(self, c: dict) -> str:
        """Where a wanted title stands today."""
        if not c.get("media"):
            return "pending"
        if c["media"] == "tv":
            return "running" if c.get("running") else "complete" if c.get("whole") else "upcoming"
        if c.get("where"):
            return "available"
        out = c.get("date") or "9999"
        return "upcoming-film" if out > today() else "cinema" if not older(out, 120) else "elsewhere"

    def places(self) -> tuple[list[str], list[str]]:
        """The watch list and the archive. They follow the fit, so a title moves from one to the other as the engine learns."""
        d = self.store.data
        watch = [i for i in d["watch"] if i not in d["shelf"]]
        archive = []
        for i in d["pool"]:
            if i not in d["shelf"] and i not in d["watch"]:
                score = self.fit.scores.get(i)
                (archive if score is not None and score < WATCH_FROM and i not in d["want"] else watch).append(i)
        return watch, archive

    def new_works(self) -> dict:
        d, out = self.store.data, {"picked": [], "watching": [], "soon": []}
        mine = {i: m["shelf"] for i, m in d["shelf"].items() if m["shelf"] in (LOVED, OKAY) and self.kind(i) == "series"}
        now = {i for i in mine if (d["shown"].get(i) or {}).get("running")}
        ahead = {i for i in mine if (d["shown"].get(i) or {}).get("nextSeason")}
        for part, ids in (("out", {*d["new"]["out"], *now}), ("soon", {*d["new"]["soon"], *ahead} - now)):
            for i in sorted(ids):
                shelf = (d["shelf"].get(i) or {}).get("shelf")
                if shelf and i not in mine:
                    continue
                c = self.card(i)
                if i in mine:
                    c["mine"] = mine[i]
                    if not (c.get("running") or c.get("nextSeason")):
                        continue
                mark = "forward" if i in d["forward"] else "want" if i in d["want"] else None
                seen = d["shown"].get(i) or {}
                coming = {"mine": i in mine, "budget": seen.get("budget"), "demand": seen.get("demand")} if part == "soon" else None
                if coming is not None and not signs(coming) and not mark:
                    continue
                c["proof"] = self._proof(i, c)
                good = i in mine or shown(mark, c["ahead"], c["score"], coming)
                c["soon"] = part == "soon"
                c["cinema"] = part == "out" and c.get("media") == "movie" and not c.get("where") and not c.get("sold")
                out["watching" if not good else "soon" if part == "soon" else "picked"].append(c)
        best = lambda c: -(c["score"] if c["score"] is not None else c["ahead"] if c["ahead"] is not None else -1)
        for name in ("picked", "watching"):
            out[name].sort(key=lambda c: (best(c), c["title"]))
        out["soon"].sort(key=lambda c: (c.get("next") if c.get("mine") else c.get("date")) or "9999")
        return {**out, "at": d["new"]["at"]}

    def _proof(self, i: str, c: dict) -> list[str]:
        o, found = self.facts(i), []
        if number(o.get("Metascore")) >= 70:
            found.append("critics")
        if (c["imdb"] or 0) >= 7.3 and (c["votes"] or 0) >= 2000:
            found.append("audience")
        if c.get("budget") and (c.get("revenue") or 0) >= 2.5 * c["budget"]:
            found.append("boxoffice")
        return found

    # ------------------------------------------------------------------------------------------------ what the page asks

    def do_state(self, _) -> dict:
        with self.lock:
            d, fit = self.store.data, self.fit
            watch, archive = self.places()
            cards = lambda ids: [self.card(i) for i in ids]
            rows = []
            for c in cards(watch):
                rows.append({**c, "why": self.why(c["const"]) if fit.ready else None, **({"stand": self.ready_to_watch(c)} if c["want"] else {})})
            shelves = {name: [] for name in SHELVES}
            for i, m in sorted(d["shelf"].items(), key=lambda x: (x[1]["on"], x[0]), reverse=True):
                shelves[m["shelf"]].append({**self.card(i), "rating": m["rating"], "on": m["on"]})
            shelves[LOVED].sort(key=lambda c: -(c["rating"] or 0))
            new = self.new_works()
            listed_already = {c["const"] for c in rows}
            wanted = [c for c in rows if c["want"]]
            for i in d["want"]:
                if i not in listed_already:
                    c = self.card(i)
                    wanted.append({**c, "stand": self.ready_to_watch(c)})
            where = {**dict.fromkeys(archive, "archive"), **dict.fromkeys(watch, "watch"), **{i: m["shelf"] for i, m in d["shelf"].items()}}
            ratings = Counter(m["rating"] for m in d["shelf"].values() if m["rating"])
            total = sum(r * n for r, n in ratings.items())
            bands = Counter(min(90, s // 10 * 10) for s in fit.scores.values())
            answers = {i: d["shelf"][i]["shelf"] if i in d["shelf"] else "unseen" for i in KNOWN if i in d["shelf"] or i in d["pool"] or i in d["watch"]}
            told = sum(len(shelves[s]) for s in ANSWERS)
            return {
                "version": self.version, **self._pulse(),
                "settings": d["settings"], "linked": {p: self.linked(p) for p in ("omdb", "tmdb")},
                "app": {"name": paths.TITLE, "version": paths.VERSION, "system": paths.SYSTEM, "repo": paths.REPO, "data": str(paths.DATA),
                        "support": paths.support(d["settings"]["lang"]), "getKey": web.GET_KEY},
                "engine": {"ready": fit.ready, "judged": fit.judged, "trust": fit.trust, "rough": ROUGH, "sure": SURE,
                           "scored": len(fit.scores), "above": sum(s >= 70 for s in fit.scores.values()),
                           "bands": {str(b): bands.get(b, 0) for b in range(90, -1, -10)}, "ahead": bool(self.ahead and self.ahead.ready)},
                "summary": {**{s: len(shelves[s]) for s in SHELVES}, "watch": len(watch), "want": len(wanted), "archive": len(archive), "told": told,
                            "average": total / sum(ratings.values()) if ratings else None, "rated10": ratings[10], "rated9": ratings[9]},
                "ratings": {str(r): ratings[r] for r in range(1, 11)},
                "taste": fit.taste() if fit.judged else {"genres": [], "directors": []},
                "watch": rows, "wanted": wanted, "archive": sorted(cards(archive), key=lambda c: -(c["score"] or 0)), "library": shelves,
                "forward": [{**self.card(i), **m, "at": where.get(i, "new")} for i, m in sorted(d["forward"].items(), key=lambda x: x[1]["on"], reverse=True)],
                "new": new, "answers": answers}

    def _pulse(self) -> dict:
        return {"version": self.version, "learning": self.learning, "scanning": self.scanning, "refused": dict(self.refused)}

    def do_pulse(self, _) -> dict:
        return self._pulse()

    def do_known(self, _) -> dict:
        with self.lock:
            return {"works": [self.card(i) for i in KNOWN]}

    def _id(self, body: dict) -> str:
        i = str(body.get("id") or "")
        if not ID.fullmatch(i):
            raise UserError("not_found")
        return i

    def _rating(self, body: dict, shelf: str) -> int | None:
        rating = body.get("rating")
        if shelf != LOVED or rating in (None, ""):
            return None
        rating = whole(rating)
        if rating is None or not 1 <= rating <= 10:
            raise UserError("rating")
        return rating

    def _put(self, i: str, shelf: str, rating: int | None) -> None:
        d = self.store.data
        d["shelf"][i] = {"shelf": shelf, "rating": rating, "on": today()}
        for name in ("pool", "watch", "want"):
            d[name].pop(i, None)
        if shelf == IGNORED:
            d["forward"].pop(i, None)

    def do_answer(self, body: dict) -> dict:
        """One of the five answers about a known title, or none to take it back."""
        i, said = self._id(body), body.get("answer")
        if i not in KNOWN:
            raise UserError("not_found")
        with self.lock:
            d = self.store.data
            if said in ANSWERS:
                self._put(i, said, self._rating(body, said))
            elif said in ("unseen", None):
                d["shelf"].pop(i, None)
                for name in ("pool", "watch", "want"):
                    d[name].pop(i, None)
                if said:
                    d["pool"][i] = today()
            else:
                raise UserError("not_found")
            return self.changed()

    def do_judge(self, body: dict) -> dict:
        i, shelf = self._id(body), body.get("shelf")
        if shelf not in SHELVES:
            raise UserError("not_found")
        with self.lock:
            self._keep_facts(i)
            self._put(i, shelf, self._rating(body, shelf))
            return self.changed()

    def _keep_facts(self, i: str) -> None:
        if i not in KNOWN and i not in self.store.data["facts"]:
            if i not in self.looked:
                raise UserError("not_found")
            self.store.data["facts"][i] = self.looked[i]

    def _where(self, i: str) -> str | None:
        d = self.store.data
        return d["shelf"][i]["shelf"] if i in d["shelf"] else "watch" if i in d["watch"] else None

    def do_add(self, body: dict) -> dict:
        """Adds a title found in the search. One that is already somewhere is moved only when the user says so."""
        i, to = self._id(body), body.get("to")
        if to not in (*SHELVES, "watch"):
            raise UserError("not_found")
        with self.lock:
            at = self._where(i)
            if at and not body.get("move"):
                raise UserError("same" if at == to else "duplicate", at=at, to=to)
            self._keep_facts(i)
            if to == "watch":
                d = self.store.data
                d["shelf"].pop(i, None)
                d["pool"].pop(i, None)
                d["watch"][i] = today()
            else:
                self._put(i, to, self._rating(body, to))
            return self.changed()

    def do_restore(self, body: dict) -> dict:
        """Out of the library (or the archive) and back to the watch list, whatever its fit."""
        i = self._id(body)
        with self.lock:
            d = self.store.data
            d["shelf"].pop(i, None)
            d["pool"].pop(i, None)
            d["watch"][i] = today()
            return self.changed()

    def do_remove(self, body: dict) -> dict:
        i = self._id(body)
        with self.lock:
            for name in ("shelf", "pool", "watch", "want", "forward"):
                self.store.data[name].pop(i, None)
            return self.changed()

    def do_want(self, body: dict) -> dict:
        i = self._id(body)
        with self.lock:
            d = self.store.data
            if body.get("on"):
                self._keep_facts(i) if i not in d["shown"] else None
                d["want"][i] = today()
            else:
                d["want"].pop(i, None)
            return self.changed(learn=False)

    def do_forward(self, body: dict) -> dict:
        i = self._id(body)
        with self.lock:
            d = self.store.data
            if body.get("on"):
                d["forward"][i] = {"on": today(), "from": str(body.get("from") or "")[:20]}
            else:
                d["forward"].pop(i, None)
            return self.changed()

    # ---------------------------------------------------------------------------------------------- searching and reading

    def _near_names(self, title: str, year: str) -> list[dict]:
        """Titles already on this computer: the search answers before any key is linked."""
        plain = lambda text: re.sub(r"[^\w]+", " ", str(text).lower()).strip()
        words = plain(title)
        found = []
        for i in {**KNOWN, **self.store.data["facts"]}:
            o = self.facts(i)
            name = plain(o.get("Title"))
            if words and words in name and (not year or str(o.get("Year", "")).startswith(year)):
                found.append((name != words, not name.startswith(words), name, i))
        return [{k: c[k] for k in ("const", "title", "year", "type", "poster")} for c in (self.card(i) for *_, i in sorted(found)[:12])]

    def do_search(self, body: dict) -> dict:
        title, year = str(body.get("title") or "").strip()[:120], re.sub(r"\D", "", str(body.get("year") or ""))[:4]
        if len(title) < 2:
            raise UserError("short")
        here = self._near_names(title, year)
        if not self.linked("omdb"):
            if here or body.get("here"):
                return {"results": here, "only": "here"}
            raise UserError("no_key", provider="omdb")
        try:
            found = web.search(title, year)
        except UserError as error:
            if here:
                return {"results": here, "only": "here", "why": error.code}
            raise
        ids = {f["const"] for f in found}
        return {"results": found + [h for h in here if h["const"] not in ids]}

    def _look(self, i: str) -> None:
        """The facts of one title, from this computer or from OMDb."""
        with self.lock:
            have = self.store.data["facts"].get(i) or self.looked.get(i) or {}
        if have.get("at") or (i in KNOWN and not self.linked("omdb")):
            return
        try:
            told = {**web.facts(i), "at": today()}
        except UserError:
            if have or i in KNOWN:
                return
            raise
        with self.lock:
            if i in self.store.data["facts"] or self._kept(i) or i in self.store.data["shelf"]:
                self.store.data["facts"][i] = told
                self.store.save()
            else:
                self.looked[i] = told

    def do_work(self, body: dict) -> dict:
        i = self._id(body)
        self._look(i)
        o = self.facts(i)
        with self.lock:
            return {"work": {**self.card(i), "released": o.get("Released", ""), "writers": listed(o.get("Writer"))[:3], "actors": listed(o.get("Actors"))[:4],
                             "language": o.get("Language", ""), "country": o.get("Country", ""), "critics": whole(o.get("Metascore")), "at": self._where(i)}}

    def do_analyze(self, body: dict) -> dict:
        i = self._id(body)
        self._look(i)
        if not self.fit.ready and self.learning or self.fit.ready and i not in self.fit.scores or (self.ahead and self.ahead.ready and i not in self.ahead.scores and self.facts(i).get("Plot")):
            self.learn()
        work = self.do_work(body)["work"]
        fit, ahead = self.fit, self.ahead
        return {"work": work, "ready": fit.ready, "trust": fit.trust, "why": fit.why(i), "lenses": fit.lenses(i),
                "ahead": {"score": ahead.scores.get(i) if ahead else None, "ready": bool(ahead and ahead.ready), "own": bool(ahead and ahead.own), "chosen": bool(ahead and ahead.chosen),
                          "plot": bool(self.facts(i).get("Plot"))}}

    # -------------------------------------------------------------------------------------------------------- keys, new

    def do_link(self, body: dict) -> dict:
        provider, key = body.get("provider"), re.sub(r"\s", "", str(body.get("key") or ""))
        if provider not in ("omdb", "tmdb"):
            raise UserError("not_found")
        if key:
            found = re.search(r"apikey=([0-9a-z]+)", key, re.I)       # OMDb's letter gives the key inside an address
            key = found.group(1) if found and provider == "omdb" else key
            web.check(provider, key)
        keys.put(provider, key or None)
        self.refused.pop(provider, None)
        self.version += 1
        self.asked = {k: v for k, v in self.asked.items() if k != "scan" and not (isinstance(k, tuple) and k[0] == provider)}
        self._fetch_now.set()
        return self.do_state({})

    def do_scan(self, _) -> dict:
        for provider in ("tmdb", "omdb"):
            if not self.linked(provider):
                raise UserError("no_key", provider=provider)
        self.scan()
        return self.do_state({})

    def do_settings(self, body: dict) -> dict:
        with self.lock:
            s = self.store.data["settings"]
            if body.get("lang") in ("en", "ar"):
                s["lang"] = body["lang"]
            if REGION.fullmatch(str(body.get("region"))) and body["region"] != s["region"]:
                s["region"] = body["region"]
                for told in self.store.data["shown"].values():      # where to watch differs from one country to another
                    told["at"] = ""
                self.asked = {}
            return self.changed(learn=False)

    # ------------------------------------------------------------------------------------------------------------ files

    def do_batch(self, body: dict) -> dict:
        """Reads a list exported from IMDb: «Your ratings» fills the library, any other list fills the watch list."""
        text = str(body.get("text") or "").lstrip("\ufeff")
        try:
            rows = list(csv.DictReader(io.StringIO(text)))
        except csv.Error:
            rows = []
        name = lambda row, *names: next((str(row[k]).strip() for k in row if k and k.strip().lower() in names and row[k]), "")
        found, seen = [], set()
        for row in rows[:20000]:
            i = name(row, "const", "imdb id", "imdbid", "tconst").lower()
            kind = re.sub(r"[^a-z]", "", name(row, "title type", "type").lower())
            if not ID.fullmatch(i) or i in seen:
                continue
            seen.add(i)
            item = {"id": i, "title": name(row, "title") or i, "year": name(row, "year")[:4], "rating": whole(name(row, "your rating")), "facts": {}}
            if kind and kind not in (*FILM_TYPES, *SERIES_TYPES):
                item["to"] = "skip"
            elif item["rating"] is not None and 1 <= item["rating"] <= 10:
                r = item["rating"]
                item["to"] = LOVED if r >= 7 else OKAY if r == 6 else BELOW if r == 5 else DISLIKED
            else:
                item["to"] = "watch"
            at = self._where(i)
            item["have"] = bool(at)
            facts = {"Title": name(row, "title"), "Year": item["year"], "Genre": name(row, "genres"), "Director": name(row, "directors"),
                     "imdbRating": name(row, "imdb rating"), "imdbVotes": name(row, "num votes"), "Runtime": name(row, "runtime (mins)"),
                     "Type": "series" if kind in SERIES_TYPES else "movie"}
            item["facts"] = {k: v for k, v in facts.items() if v}
            found.append(item)
        if not found:
            raise UserError("bad_list")
        batch = secrets.token_hex(8)
        self.batches = {batch: found}
        add = [f for f in found if not f["have"] and f["to"] != "skip"]
        return {"batch": batch, "summary": {**Counter(f["to"] for f in add), "have": sum(f["have"] for f in found), "skip": sum(f["to"] == "skip" and not f["have"] for f in found)},
                "add": len(add), "rows": [{k: f[k] for k in ("title", "year", "rating", "to", "have")} for f in found[:250]], "all": len(found)}

    def do_batch_keep(self, body: dict) -> dict:
        rows = self.batches.pop(str(body.get("batch")), None)
        if rows is None:
            raise UserError("bad_list")
        with self.lock:
            d, count = self.store.data, 0
            for f in rows:
                i = f["id"]
                if f["to"] == "skip" or self._where(i):
                    continue
                if i not in KNOWN:
                    d["facts"].setdefault(i, f["facts"])
                if f["to"] == "watch":
                    d["pool"].pop(i, None)
                    d["watch"][i] = today()
                else:
                    self._put(i, f["to"], f["rating"] if f["to"] == LOVED else None)
                count += 1
            return {**self.changed(), "added": count}

    def do_export(self, _) -> dict:
        saved = self.store.export()
        if self.window:
            return {"saved": self.window.save_file(f"Cinema Taste {today()}.json", saved)}
        return {"file": saved}

    def do_import(self, body: dict) -> dict:
        self.store.replace(body.get("file"))
        self.looked = {}
        return self.changed()

    def do_wipe(self, body: dict) -> dict:
        """Deletes the library and, when asked, the keys."""
        with self.lock:
            settings = self.store.data["settings"]
            self.store.data = {**empty(), "settings": settings}
            self.looked = {}
            for provider in ("omdb", "tmdb"):
                keys.put(provider, None)
            self.refused = {}
            return self.changed()

    def do_open(self, body: dict) -> dict:
        url = str(body.get("url") or "")
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc not in OPENS:
            raise UserError("not_found")
        webbrowser.open(url)
        return {}

    def do_show(self, _) -> dict:
        if self.window:
            self.window.show()
        return {}

    def do_quit(self, _) -> dict:
        if self.window:
            threading.Timer(.1, self.window.quit).start()
        return {}
