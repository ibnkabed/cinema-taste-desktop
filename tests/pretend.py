"""Invented OMDb and TMDb, and an invented viewer: the tests and the pictures of the app touch no service and no one's library."""
from __future__ import annotations

import re
import sys
import zlib
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from ct import keys, web  # noqa: E402
from ct.engine import KNOWN  # noqa: E402
from ct.errors import UserError  # noqa: E402

DAY = lambda n: (date.today() + timedelta(n)).isoformat()  # noqa: E731
STORIES = {
    "Crime": "A tired detective reopens a murder case and finds that the police, the mob and his own family kept the same secret.",
    "Mystery": "A missing girl, a silent village and an investigator who begins to doubt what he remembers about the night it happened.",
    "Animation": "A small creature leaves home on a cheerful journey, makes unlikely friends and learns to sing before the great festival.",
    "Romance": "Two strangers share a train, a summer and a promise, and meet again years later at the wedding of an old friend.",
    "Sci-Fi": "The crew of a distant station receives a signal from the future, and must decide which of them it is meant for.",
    "Horror": "A family moves into a house whose cellar is one room larger every night, and something in it knows their names.",
    "Drama": "A father and his son reopen the family workshop, and with it an old quarrel the town has never forgotten.",
}
NEW = {     # number -> the whole invented title
    9001: ("tt9900001", "The Quiet Informant", "movie", "Crime, Mystery, Thriller", "Mara Ellison", 8.1, 48210, 84, {"release_date": DAY(-40), "budget": 32e6, "revenue": 121e6, "watch": ["Netflix"]}),
    9002: ("tt9900002", "Harbour of Glass", "movie", "Crime, Drama", "Jonas Verne", 7.4, 9120, 71, {"release_date": DAY(-18), "budget": 18e6, "revenue": 22e6}),
    9003: ("tt9900003", "Summer Petals", "movie", "Romance, Comedy", "Lily Hart", 5.9, 3020, 48, {"release_date": DAY(-25), "budget": 9e6, "revenue": 6e6, "watch": ["Prime Video"]}),
    9004: ("tt9900004", "The Ninth Witness", "series", "Crime, Drama, Mystery", "Mara Ellison", 8.6, 30110, None, {"first_air_date": DAY(-30), "season": 1, "aired": 5, "size": 8, "next": DAY(4), "watch": ["Max"], "net": "HBO"}),
    9005: ("tt9900005", "Puddle and Friends", "movie", "Animation, Family", "Otto Lind", 6.8, 5300, 60, {"release_date": DAY(-60), "budget": 80e6, "revenue": 240e6, "watch": ["Disney Plus"]}),
    9006: ("tt9900006", "Cold Ledger", "movie", "Crime, Thriller", "Jonas Verne", None, None, None, {"release_date": DAY(47), "budget": 140e6, "popularity": 90}),
    9007: ("tt9900007", "The Cartographer's Alibi", "series", "Mystery, Crime", "Ada Quill", None, None, None, {"first_air_date": DAY(83), "season": 0, "popularity": 140, "net": "Netflix"}),
}
BY_ID = {v[0]: (n, v) for n, v in NEW.items()}
calls: list[str] = []
mood = {"omdb": "", "tmdb": ""}         # "limit", "offline": what the service does next
posters: dict[str, str] = {}            # id -> poster path, for a local look with pictures


def story(genres: str, i: str) -> str:
    first = next((g for g in STORIES if g in genres), "Drama")
    return STORIES[first]


def omdb(ask: dict) -> dict:
    if ask["apikey"] == "wrong":
        return {"Response": "False", "Error": "Invalid API key!"}
    if "s" in ask:
        words = ask["s"].lower()
        found = [{"Title": v[1], "Year": "2026", "imdbID": v[0], "Type": v[2], "Poster": "N/A"} for v in NEW.values() if words in v[1].lower()]
        found += [{"Title": o["Title"], "Year": str(o["Year"]), "imdbID": i, "Type": o["Type"], "Poster": "N/A"} for i, o in KNOWN.items() if words in o["Title"].lower()][:8]
        return {"Response": "True", "Search": found} if found else {"Response": "False", "Error": "Movie not found!"}
    i = ask.get("i") or next((v[0] for v in NEW.values() if v[1].lower() == ask["t"].lower()), "")
    if i in BY_ID:
        _, (_, title, kind, genres, by, imdb, votes, critics, more) = BY_ID[i]
        return {"Response": "True", "imdbID": i, "Title": title, "Year": (more.get("release_date") or more["first_air_date"])[:4], "Type": kind, "Genre": genres, "Director": by,
                "Writer": "Nora Vale", "Actors": "Iris Lowe, Sam Carrow", "Runtime": "118 min", "Plot": story(genres, i), "Country": "United States", "Language": "English",
                "imdbRating": str(imdb or "N/A"), "imdbVotes": f"{votes:,}" if votes else "N/A", "Metascore": str(critics or "N/A"), "Poster": "N/A"}
    if i in KNOWN:
        o, n = KNOWN[i], zlib.crc32(i.encode())
        names = {k: ", ".join(v) if isinstance(v, list) else v for k, v in o.items()}
        return {**names, "Response": "True", "imdbID": i, "Plot": story(str(names["Genre"]), i), "imdbRating": str(round(6.5 + n % 28 / 10, 1)), "imdbVotes": f"{200000 + n % 1900000:,}",
                "Metascore": str(55 + n % 40), "Poster": "N/A", "Country": "United States", "Language": "English"}
    return {"Response": "False", "Error": "Incorrect IMDb ID."}


def tmdb(path: str, ask: dict) -> dict:
    if path == "configuration":
        return {}
    if path.startswith("find/"):
        i = path[5:]
        if i in BY_ID:
            n, v = BY_ID[i]
            return {f"{'tv' if v[2] == 'series' else 'movie'}_results": [{"id": n, "poster_path": None}]}
        if i in KNOWN:
            return {f"{'tv' if KNOWN[i]['Type'] == 'series' else 'movie'}_results": [{"id": int(i[2:]), "poster_path": posters.get(i)}]}
        return {}
    if path.startswith("discover/"):
        media, soon = path[9:], any(v > date.today().isoformat() for k, v in ask.items() if k.endswith("date.gte"))
        day = lambda v: v[8].get("release_date") or v[8]["first_air_date"]
        return {"total_pages": 1, "results": [{"id": n} for n, v in NEW.items() if (v[2] == "series") == (media == "tv") and (day(v) > date.today().isoformat()) == soon]}
    media, n = re.fullmatch(r"(movie|tv)/(\d+)", path).groups()
    n = int(n)
    if n in NEW:
        i, title, _, genres, _, _, _, _, m = NEW[n]
    else:
        i = f"tt{n:07d}"
        o, k = KNOWN[i], zlib.crc32(i.encode())
        title, genres = o["Title"], "Drama"
        m = {"release_date": f"{o['Year']}-06-01", "first_air_date": f"{o['Year']}-06-01", "budget": (20 + k % 150) * 1e6, "revenue": (60 + k % 900) * 1e6,
             "watch": [["Netflix"], ["Prime Video"], ["Max"], []][k % 4], "season": 2 + k % 5, "aired": 8, "size": 8, "net": "HBO", "ended": k % 3 > 0}
    places = {r: {"flatrate": [{"provider_name": p} for p in m.get("watch", [])]} for r in ("US", "SA")}
    t = {"id": n, "external_ids": {"imdb_id": i}, "title": title, "name": title, "poster_path": posters.get(i), "popularity": m.get("popularity", 30),
         "watch/providers": {"results": places}, "genres": [{"name": g} for g in genres.split(", ")]}
    if media == "movie":
        return {**t, "release_date": m["release_date"], "budget": m["budget"], "revenue": m.get("revenue", 0)}
    s = m["season"]
    return {**t, "first_air_date": m["first_air_date"], "networks": [{"name": m["net"]}], "status": "Ended" if m.get("ended") else "Returning Series",
            "seasons": [{"season_number": k, "air_date": m["first_air_date"], "episode_count": m["size"]} for k in range(1, s + 1)],
            "last_episode_to_air": {"season_number": s, "episode_number": m["aired"], "air_date": DAY(-3)} if s else None,
            "next_episode_to_air": {"season_number": s, "air_date": m["next"]} if m.get("next") else None}


def _read(url: str, headers=None, timeout: int = 0) -> dict:
    parts = urlsplit(url)
    ask = {k: v[0] for k, v in parse_qs(parts.query).items()}
    provider = "omdb" if "omdbapi" in parts.netloc else "tmdb"
    calls.append(provider + " " + (ask.get("i") or ask.get("s") or ask.get("t") or parts.path))
    if mood[provider] == "offline":
        raise OSError("no connection")
    if mood[provider] == "limit":
        raise UserError("limit", provider=provider)
    return omdb(ask) if provider == "omdb" else tmdb(parts.path.removeprefix("/3/"), ask)


def begin(linked: bool = True) -> None:
    """From here on nothing leaves the computer."""
    web._read = _read
    calls.clear()
    mood.update(omdb="", tmdb="")
    for provider in ("omdb", "tmdb"):
        keys.put(provider, "invented" if linked else None)


def viewer(service, count: int, save: bool = True) -> None:
    """A viewer who loves crime and mystery, dislikes animation and romance, and has not seen the rest."""
    d = service.store.data
    for n, (i, o) in enumerate(list(KNOWN.items())[:count]):
        g = o["Genre"]
        crime, soft = "Crime" in g or "Mystery" in g, "Animation" in g or "Romance" in g
        if crime and not soft:
            service._put(i, "loved", 10 if n % 9 == 0 else 9 if n % 4 == 0 else 8 if n % 3 else 7)
        elif soft and not crime:
            service._put(i, "disliked", None)
        elif n % 11 == 0:
            service._put(i, "okay", None)
        elif n % 13 == 0:
            service._put(i, "below", None)
        elif n % 17 == 0:
            service._put(i, "ignored", None)
        else:
            d["pool"][i] = date.today().isoformat()
    for n, i in enumerate(list(d["pool"])[:14]):
        if n % 3 == 0:
            d["want"][i] = date.today().isoformat()
        elif n % 3 == 1:
            d["forward"][i] = {"on": date.today().isoformat(), "from": "watch"}
    if save:
        service.store.save()
