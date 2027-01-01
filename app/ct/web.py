"""The two services the user links: OMDb for the facts of a title, TMDb for its poster, where to watch it and what is new.

What the engine learns from comes from OMDb alone. What TMDb says is shown, never learned from, and is kept under six months.
"""
from __future__ import annotations

import json
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

from . import keys
from .errors import UserError

OMDB, TMDB = "https://www.omdbapi.com/", "https://api.themoviedb.org/3/"
GET_KEY = {"omdb": "https://www.omdbapi.com/apikey.aspx", "tmdb": "https://www.themoviedb.org/settings/api"}
KEPT = ("Title", "Year", "Rated", "Released", "Runtime", "Genre", "Director", "Writer", "Actors", "Plot", "Language", "Country",
        "Awards", "Poster", "Ratings", "Metascore", "imdbRating", "imdbVotes", "Type", "totalSeasons")
SERIES = ("series", "tv")
NOT_STORIES = "10767|10763|10764|10766"       # talk, news, reality and soap


def _context():
    if sys.platform == "darwin":            # the app's own Python finds no certificates on a Mac
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    return None


def _read(url: str, headers: dict | None = None, timeout: int = 20) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "CinemaTasteDesktop", "Accept": "application/json", **(headers or {})})
    with urllib.request.urlopen(request, timeout=timeout, context=_context()) as reply:    # noqa: S310 - the two https addresses above
        return json.loads(reply.read().decode("utf-8"))


def _fetch(provider: str, url: str, headers: dict | None = None) -> dict:
    try:
        return _read(url, headers)
    except urllib.error.HTTPError as error:
        try:
            told = json.loads(error.read().decode("utf-8", "replace"))
        except ValueError:
            told = {}
        said = str(told.get("Error") or told.get("status_message") or "")
        if "limit" in said.lower() or error.code == 429:
            raise UserError("limit", provider=provider) from None
        if error.code in (401, 403):
            raise UserError("bad_key", provider=provider) from None
        if error.code == 404:
            raise UserError("not_found") from None
        raise UserError("service", provider=provider) from None
    except (OSError, ValueError):           # never the address: it carries the key
        raise UserError("offline", provider=provider) from None


# ----------------------------------------------------------------------------------------------------------------- OMDb

def omdb(key: str | None = None, **ask) -> dict:
    key = key or keys.get("omdb")
    if not key:
        raise UserError("no_key", provider="omdb")
    told = _fetch("omdb", OMDB + "?" + urllib.parse.urlencode({**ask, "apikey": key}))
    if str(told.get("Response")) != "True":
        said = str(told.get("Error") or "").lower()
        if "limit" in said:
            raise UserError("limit", provider="omdb")
        if "key" in said:
            raise UserError("bad_key", provider="omdb")
        raise UserError("not_found")
    return told


def facts(imdb_id: str) -> dict:
    told = omdb(i=imdb_id, plot="full")
    return {k: told[k] for k in KEPT if told.get(k) not in (None, "", "N/A")}


def search(title: str, year: str = "") -> list[dict]:
    ask = {"s": title, **({"y": year} if year else {})}
    try:
        found = omdb(**ask).get("Search") or []
    except UserError as error:
        if error.code != "not_found":
            raise
        found = []
    if not found:                       # too many results for a short name, or a name it only knows exactly
        try:
            one = omdb(t=title, **({"y": year} if year else {}))
            found = [one]
        except UserError as error:
            if error.code != "not_found":
                raise
    return [{"const": f["imdbID"], "title": f.get("Title", ""), "year": str(f.get("Year", ""))[:4], "type": f.get("Type", ""),
             "poster": f.get("Poster") if str(f.get("Poster", "")).startswith("https://") else ""}
            for f in found if f.get("Type") in ("movie", "series") and re.fullmatch(r"tt\d{7,10}", str(f.get("imdbID")))]


# ----------------------------------------------------------------------------------------------------------------- TMDb

def tmdb(path: str, key: str | None = None, **ask) -> dict:
    key = key or keys.get("tmdb")
    if not key:
        raise UserError("no_key", provider="tmdb")
    headers = {}
    if len(key) > 60:                   # TMDb gives two: a short key and a long read token; either one works here
        headers["Authorization"] = "Bearer " + key
    else:
        ask["api_key"] = key
    return _fetch("tmdb", TMDB + path + "?" + urllib.parse.urlencode(ask), headers)


def check(provider: str, key: str) -> None:
    """Raises when the key does not work."""
    if provider == "omdb":
        omdb(key=key, i="tt0111161")
    else:
        tmdb("configuration", key=key)


def find(imdb_id: str) -> dict | None:
    told = tmdb(f"find/{imdb_id}", external_source="imdb_id")
    for kind in ("movie", "tv"):
        for hit in told.get(f"{kind}_results") or []:
            return {"media": kind, "tmdb": hit["id"], "poster": hit.get("poster_path") or ""}
    return None


def _day(text) -> date | None:
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def details(media: str, number: int, region: str) -> dict:
    """What the cards show of a title: poster, cost and income, seasons, and where it is watched."""
    t = tmdb(f"{media}/{number}", append_to_response="external_ids,watch/providers")
    places = ((t.get("watch/providers") or {}).get("results") or {}).get(region) or {}
    out = {"media": media, "tmdb": number, "imdb": (t.get("external_ids") or {}).get("imdb_id") or t.get("imdb_id") or "",
           "title": t.get("title") or t.get("name") or "", "poster": t.get("poster_path") or "", "demand": t.get("popularity") or 0,
           "where": [p["provider_name"] for kind in ("flatrate", "free", "ads") for p in places.get(kind) or []][:4],
           "sold": [p["provider_name"] for kind in ("rent", "buy") for p in places.get(kind) or []][:2],
           "genres": [g["name"] for g in t.get("genres") or []]}
    today = date.today()
    if media == "movie":
        out.update(date=t.get("release_date") or "", budget=t.get("budget") or 0, revenue=t.get("revenue") or 0)
        return out
    last, coming = t.get("last_episode_to_air") or {}, t.get("next_episode_to_air") or {}
    seasons = [s for s in t.get("seasons") or [] if s.get("season_number")]
    ended = str(t.get("status")) in ("Ended", "Canceled")
    running = coming.get("season_number") if coming and coming.get("season_number") == last.get("season_number") else None
    whole = [s["season_number"] for s in seasons if (_day(s.get("air_date")) or today + timedelta(1)) <= today and s["season_number"] != running]
    now = running or last.get("season_number") or 0
    size = next((s.get("episode_count") for s in seasons if s["season_number"] == now), 0)
    out.update(date=t.get("first_air_date") or "", network=next((n["name"] for n in t.get("networks") or []), ""), ended=ended, whole=len(whole),
               season=now, running=bool(running), aired=last.get("episode_number") or 0, episodes=size or 0, last=last.get("air_date") or "",
               next=coming.get("air_date") or "", nextSeason=coming.get("season_number") if coming and not running else None)
    return out


def new_numbers(region: str) -> dict[str, list[tuple[str, int]]]:
    """The titles worth a look now: films out in the last 90 days, series on the air, and what is coming within a year."""
    today = date.today()
    ago, ahead = (lambda d: (today - timedelta(d)).isoformat()), (lambda d: (today + timedelta(d)).isoformat())
    asks = {
        "out": [("movie", {"primary_release_date.gte": ago(90), "primary_release_date.lte": today.isoformat(), "vote_count.gte": 15}),
                ("tv", {"air_date.gte": ago(30), "air_date.lte": today.isoformat(), "vote_count.gte": 30, "without_genres": NOT_STORIES})],
        "soon": [("movie", {"primary_release_date.gte": ahead(1), "primary_release_date.lte": ahead(365)}),
                 ("tv", {"first_air_date.gte": ahead(1), "first_air_date.lte": ahead(365), "without_genres": NOT_STORIES})]}
    found: dict[str, list[tuple[str, int]]] = {}
    for part, lists in asks.items():
        found[part] = []
        for media, ask in lists:
            for page in (1, 2):
                told = tmdb(f"discover/{media}", sort_by="popularity.desc", include_adult="false", page=page, watch_region=region, **ask)
                found[part] += [(media, hit["id"]) for hit in told.get("results") or []]
                if page >= int(told.get("total_pages") or 1):
                    break
    return found
