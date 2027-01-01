"""The fit: from 0 to 100, how likely a title is to end up among the ones you loved.

Plain arithmetic on this computer, with no AI model and no service behind it. The same library always gives the same numbers,
and every title added to the library changes them. Two judgments are added together:

  facts   how titles with these facts (ratings of critics and audience, genre, country, length, age, people) ended in your
          library: a forest of yes/no questions, each asked of your own loved and disliked titles
  story   how close the plot, the genre and the tone are to what you loved, against what you disliked, what does not
          interest you, and ordinary titles you have said nothing about

The first answers come from five hundred widely known titles that ship with the app (known.json): the user says what they thought of
the ones they have seen, and the engine learns from that alone, with no key and no connection. Those titles are always read from
their bare facts, without ratings or plot. Every other title is read from what OMDb gives with the user's own key. Nothing from
TMDb enters the engine.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

VERSION = "fit-2"
LOVED, OKAY, BELOW, DISLIKED, IGNORED = "loved", "okay", "below", "disliked", "ignored"
SHELVES = (LOVED, OKAY, BELOW, DISLIKED, IGNORED)
ROUGH, SURE = 80, 150              # judged titles: below the first a number is a guess, from the second on it is dependable
FAMOUS = .8                         # what the world has watched most is a little above the ordinary, before any taste
OWN = .3                            # the most the library says about the scale; the ordinary titles say the rest
STEEPEST = 1.6                      # how much steeper than a young library's scale a grown one may be
LEAST_LOVED = 5                     # fewer loved titles than this, and no number is honest
ANCHOR_LOVED, ANCHOR_DISLIKED = 72.0, 35.0      # where the middle loved and the middle disliked title land
ORDINARY, TOP_SHARE, TOP = 47.0, 88.0, 80.0     # in a young library: the middle ordinary title, and the share of them below 80
SETTLED = (150, 60)                 # loved and disliked titles after which the library alone sets the scale
FACTS_WEIGHT, FACTS_CAP, STORY_WEIGHT = 1.5, 1.5, 0.75
TREES, LEAF, BINS = 400, 5, 64
BACKGROUND = 1500                   # ordinary titles the story is compared with
VOTE_BANDS = (0, 50e3, 100e3, 200e3, 500e3)
GENRES = ("Action", "Adventure", "Animation", "Biography", "Comedy", "Crime", "Documentary", "Drama", "Family", "Fantasy", "History",
          "Horror", "Music", "Musical", "Mystery", "Romance", "Sci-Fi", "Sport", "Thriller", "War", "Western")
RATED = ("G", "PG", "PG-13", "R", "TV-MA", "TV-14", "NC-17", "Not Rated", "TV-PG")
PEOPLE = (("director", "Director", 99), ("writer", "Writer", 99), ("actor", "Actors", 3))
NAN = math.nan
_STOP = frozenset("""a about above after again against all along also although am among an and another any are around as at away back be
became because become becomes been before begin begins behind being below between both but by can cannot come comes could did do does
doing down during each either else ever every few find finds first for from further get gets give gives go goes had has have having he
her here hers herself him himself his how however i if in into is it its itself just keep know less made make makes many may me might
more most much must my myself never new no nor not now of off on once one only onto or other others our out over own per put rather
really same see she should since so some still such take takes than that the their theirs them themselves then there these they this
those though three through to together too toward towards two under until up upon us very was we well were what when where whether
which while who whom whose why will with within without would yet you your yours""".split())
_WORD = re.compile(r"[a-z0-9]{2,}")


def _known() -> dict[str, dict]:
    bundle = json.loads((Path(__file__).parent / "known.json").read_text(encoding="utf-8"))
    return {row[0]: {**dict(zip(bundle["fields"], row)), "imdbVotes": "500,000"} for row in bundle["titles"]}


KNOWN = _known()                    # in the order they are asked about


def number(value) -> float:
    found = re.search(r"\d+(?:\.\d+)?", str(value or "").replace(",", ""))
    return float(found.group()) if found else NAN


def listed(value) -> list[str]:
    names = (re.sub(r"\s*\(.*?\)", "", x).strip() for x in str(value or "").split(","))
    return [x for x in names if x and x != "N/A"]


class Title:
    """What the engine reads of one title, from OMDb's answer about it."""
    __slots__ = ("id", "name", "votes", "facts", "people", "genres", "countries", "words", "side", "imdb", "critics")

    def __init__(self, imdb_id: str, o: dict):
        ratings = {r.get("Source"): r.get("Value") for r in (o.get("Ratings") or []) if isinstance(r, dict)}
        self.id, self.name = imdb_id, str(o.get("Title") or "")
        self.imdb, self.votes = number(o.get("imdbRating")), number(o.get("imdbVotes"))
        critics = number(ratings.get("Metacritic") or o.get("Metascore"))
        self.critics = critics
        self.genres = [g for g in GENRES if g in listed(o.get("Genre"))]
        self.countries = listed(o.get("Country"))
        country, language, rated = str(o.get("Country") or ""), str(o.get("Language") or ""), str(o.get("Rated") or "")
        series = float(str(o.get("Type") or "").lower() == "series")
        genres = [float(g in self.genres) for g in GENRES]
        ages = [float(rated == r) for r in RATED]
        english = float(language.startswith("English"))
        known = bool(self.countries)
        place = ([float(country.startswith("United States")), float("United Kingdom" in country),
                  float(not country.startswith(("United States", "United Kingdom"))), english, float(len(self.countries))]
                 if known else [NAN] * 5)
        self.facts = [self.imdb, critics, number(ratings.get("Rotten Tomatoes")), number(o.get("Runtime")),
                      number(str(o.get("Year") or "")[:4]), series, critics - 10 * self.imdb, *genres, *ages, *place]
        self.people = {kind: listed(o.get(field))[:most] for kind, field, most in PEOPLE}
        self.words = [w for w in _WORD.findall(str(o.get("Plot") or "").lower()) if w not in _STOP]
        quality = [0.0 if math.isnan(v) else v for v in ((self.imdb - 6.8) * .5, (critics - 60) / 34)]
        self.side = [g * .5 for g in genres] + [a * .3 for a in (*ages, series, english)] + quality


# ---------------------------------------------------------------------------------------------------------------- facts

class _Forest:
    """A random forest with a fixed seed: many small trees of yes/no questions, each grown on its own draw of the library."""

    def __init__(self, x: np.ndarray, y: np.ndarray, trees: int = TREES):
        self.fill = np.array([np.nanmean(c) if not np.isnan(c).all() else 0.0 for c in x.T])
        x = np.where(np.isnan(x), self.fill, x)
        n, f = x.shape
        self.edges = []
        for c in x.T:
            values = np.unique(c)
            middle = (values[1:] + values[:-1]) / 2
            if len(middle) > BINS - 1:
                middle = np.unique(np.quantile(c, np.linspace(0, 1, BINS + 1)[1:-1], method="midpoint"))
            self.edges.append(middle)
        binned = self._bin(x)
        rng, self.trees = np.random.default_rng(1), []
        pick = max(1, int(math.sqrt(f)))
        offset = np.arange(f) * BINS
        for _ in range(trees):
            drawn = np.bincount(rng.integers(0, n, n), minlength=n)
            at = np.flatnonzero(drawn)
            if len(set(y[at])) < 2:
                continue
            b, t, w = binned[at], y[at], drawn[at].astype(float)
            for side in (0, 1):                         # loved and disliked weigh the same, however many each has
                w[t == side] *= len(at) / (2 * w[t == side].sum())
            self.trees.append(self._grow(b, t, w, rng, pick, f, offset))

    def _bin(self, x: np.ndarray) -> np.ndarray:
        return np.stack([np.searchsorted(e, c, side="left") for e, c in zip(self.edges, x.T)], axis=1)

    @staticmethod
    def _grow(b, t, w, rng, pick, f, offset):
        feature, cut, left, value = [-1], [0], [0], [float((w * t).sum() / w.sum())]
        node, live = np.zeros(len(b), int), [0]
        while live:
            index = np.full(len(feature), -1)
            index[live] = np.arange(len(live))
            inside = np.flatnonzero(index[node] >= 0)
            k = len(live)
            cell = (index[node[inside]][:, None] * (f * BINS) + offset + b[inside]).ravel()
            size = k * f * BINS
            shape = (k, f, BINS)
            count = np.bincount(cell, minlength=size).reshape(shape).cumsum(2)
            total = np.bincount(cell, np.repeat(w[inside], f), size).reshape(shape).cumsum(2)
            loved = np.bincount(cell, np.repeat((w * t)[inside], f), size).reshape(shape).cumsum(2)
            n_all, w_all, l_all = count[:, :, -1:], total[:, :, -1:], loved[:, :, -1:]
            n_r, w_r, l_r = n_all - count, w_all - total, l_all - loved
            fits = (count >= LEAF) & (n_r >= LEAF)
            with np.errstate(divide="ignore", invalid="ignore"):
                purity = np.where(fits, (loved ** 2 + (total - loved) ** 2) / total + (l_r ** 2 + (w_r - l_r) ** 2) / w_r, -1.0)
            best_cut = purity.argmax(2)
            best = np.take_along_axis(purity, best_cut[:, :, None], 2)[:, :, 0]
            order = rng.random((k, f))                  # each node asks about a few facts it draws, among those that can split it
            order[best < 0] = 2.0
            allowed = order <= np.partition(order, pick - 1, axis=1)[:, pick - 1:pick]
            best = np.where(allowed, best, -1.0)
            chosen = best.argmax(1)
            now = ((l_all ** 2 + (w_all - l_all) ** 2) / w_all)[:, 0, 0]
            gain = best[np.arange(k), chosen] - now
            following = []
            for j, parent in enumerate(live):
                if gain[j] <= 1e-9:
                    continue
                c, at = int(chosen[j]), int(best_cut[j, chosen[j]])
                feature[parent], cut[parent], left[parent] = c, at, len(feature)
                for share, whole in ((loved[j, c, at], total[j, c, at]), (l_r[j, c, at], w_r[j, c, at])):
                    following.append(len(feature))
                    feature.append(-1)
                    cut.append(0)
                    left.append(0)
                    value.append(float(share / whole))
            fa, ca, la = np.array(feature), np.array(cut), np.array(left)
            asked = fa[node]
            moving = np.flatnonzero((asked >= 0) & (index[node] >= 0))
            at = node[moving]
            node[moving] = la[at] + (b[moving, fa[at]] > ca[at])
            live = following
        return np.array(feature), np.array(cut), np.array(left), np.array(value)

    def log_odds(self, x: np.ndarray) -> np.ndarray:
        if not self.trees:
            return np.zeros(len(x))
        b = self._bin(np.where(np.isnan(x), self.fill, x))
        rows, total = np.arange(len(b)), np.zeros(len(b))
        for feature, cut, left, value in self.trees:
            node = np.zeros(len(b), int)
            while True:
                asked = feature[node]
                go = asked >= 0
                if not go.any():
                    break
                node = np.where(go, left[node] + (b[rows, asked] > cut[node]), node)
            total += value[node]
        p = np.clip(total / len(self.trees), .001, .999)
        return np.log(p / (1 - p))


def _people_ledger(titles, marks) -> dict:
    ledger = defaultdict(list)
    for i, loved in marks.items():
        for kind, names in titles[i].people.items():
            for name in names:
                ledger[kind, name].append((i, loved))
    return ledger


def _people(t: Title, ledger: dict) -> list[float]:
    """The share of loved titles among the director's, writer's and actors' others in the library."""
    out = []
    for kind, _, _ in PEOPLE:
        shares = []
        for name in t.people[kind]:
            hits = [loved for i, loved in ledger.get((kind, name), ()) if i != t.id]
            if hits:
                shares.append((sum(hits) + 1.6) / (len(hits) + 2))
        out += [min(shares), max(shares), float(len(shares))] if shares else [NAN, NAN, 0.0]
    return out


def _facts(titles, train: dict[str, int], ask: list[str], trees: int = TREES) -> np.ndarray:
    ledger = _people_ledger(titles, train)
    x = np.array([titles[i].facts + _people(titles[i], ledger) for i in train])
    forest = _Forest(x, np.array(list(train.values())), trees)
    return forest.log_odds(np.array([titles[i].facts + _people(titles[i], ledger) for i in ask]))


# ---------------------------------------------------------------------------------------------------------------- story

class _Stories:
    """Every plot as weighted words (rarer words weigh more), with genre, tone and the ratings beside them."""

    def __init__(self, titles: dict[str, Title]):
        self.ids = list(titles)
        self.row = {i: n for n, i in enumerate(self.ids)}
        seen, counts = defaultdict(int), []
        for i in self.ids:
            own = defaultdict(int)
            for w in titles[i].words:
                own[w] += 1
            counts.append(own)
            for w in own:
                seen[w] += 1
        least = 3 if len(self.ids) > 300 else 2
        self.word = {w: n for n, w in enumerate(sorted(w for w, c in seen.items() if c >= least))}
        rare = {w: math.log((1 + len(self.ids)) / (1 + seen[w])) + 1 for w in self.word}
        rows, cols, values = [], [], []
        for n, (i, own) in enumerate(zip(self.ids, counts)):
            line = [(self.word[w], (1 + math.log(c)) * rare[w]) for w, c in own.items() if w in self.word]
            size = math.sqrt(sum(v * v for _, v in line)) or 1.0
            rows += [n] * len(line)
            cols += [c for c, _ in line]
            values += [v / size for _, v in line]
        self.rows, self.cols, self.values = np.array(rows, int), np.array(cols, int), np.array(values)
        self.side = np.array([titles[i].side for i in self.ids])
        self.starts = np.searchsorted(self.rows, np.arange(len(self.ids) + 1))

    def project(self, words: np.ndarray, side: np.ndarray) -> np.ndarray:
        return np.bincount(self.rows, self.values * words[self.cols], len(self.ids)) + self.side @ side

    def near(self, i: str, others: list[str]) -> list[tuple[float, str]]:
        """The closest stories among `others`, nearest first."""
        n = self.row[i]
        words = np.zeros(len(self.word))
        mine = slice(self.starts[n], self.starts[n + 1])
        words[self.cols[mine]] = self.values[mine]
        close = self.project(words, self.side[n] * .8)
        return sorted(((float(close[self.row[o]]), o) for o in others if o != i), reverse=True)

    def learn(self, loved: dict[str, float], against: dict[str, float]) -> tuple[np.ndarray, np.ndarray, float]:
        """The weight of every word and genre: what tells the loved ones from the rest. Ridge logistic fit, solved the same way
        every time."""
        train = [*loved, *against]
        at = np.array([self.row[i] for i in train])
        place = np.full(len(self.ids), -1)
        place[at] = np.arange(len(at))
        use = place[self.rows] >= 0
        r, c, v = place[self.rows[use]], self.cols[use], self.values[use]
        side = self.side[at]
        y = np.array([1.0] * len(loved) + [0.0] * len(against))
        w = np.array([*loved.values(), *against.values()])
        w[y == 1] /= w[y == 1].sum()
        w[y == 0] /= w[y == 0].sum()
        w *= len(train) / 2
        words = len(self.word)
        size = words + side.shape[1] + 1

        def forward(b):
            return np.bincount(r, v * b[c], len(train)) + side @ b[words:-1] + b[-1]

        def backward(e):
            return np.concatenate([np.bincount(c, v * e[r], words), side.T @ e, [e.sum()]])
        ridge = np.ones(size)
        ridge[-1] = 0.0
        b = np.zeros(size)
        for _ in range(12):                 # Newton's steps, each solved by conjugate gradients
            p = 1 / (1 + np.exp(-np.clip(forward(b), -30, 30)))
            slope = backward(w * (p - y)) + ridge * b
            if np.abs(slope).max() < 1e-4:
                break
            bend = w * p * (1 - p)
            step, left = np.zeros(size), -slope
            way, rest = left.copy(), float(left @ left)
            aim = rest * 1e-8
            for _ in range(120):
                turned = backward(bend * forward(way)) + ridge * way
                move = rest / float(way @ turned)
                step += move * way
                left -= move * turned
                new = float(left @ left)
                if new < aim:
                    break
                way = left + (new / rest) * way
                rest = new
            b += step
        return b[:words], b[words:-1], float(b[-1])


def _rating_weight(rating) -> float:
    r = number(rating)
    return 1.0 if math.isnan(r) else 2.0 if r >= 10 else 1.5 if r >= 9 else 1.0 if r >= 8 else .6


# ------------------------------------------------------------------------------------------------------------- together

def _band(votes: float) -> int:
    return max(k for k, edge in enumerate(VOTE_BANDS) if (0 if math.isnan(votes) else votes) >= edge)


def _by_band(values: np.ndarray, bands: np.ndarray, like: np.ndarray, like_bands: np.ndarray) -> np.ndarray:
    """Each title beside others about as famous as itself: what people dislike is mostly famous, so fame alone must not count."""
    out = np.zeros(len(values))
    for k in np.unique(bands):
        peers = like[like_bands == k]
        peers = peers if len(peers) >= 20 else like
        out[bands == k] = (values[bands == k] - peers.mean()) / (peers.std() or 1.0)
    return np.clip(out, -FACTS_CAP, FACTS_CAP)


def _steady(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _logit(percent: float) -> float:
    return math.log(percent / (100 - percent))


class Fit:
    """Everything learned from one library. Build it again whenever the library changes."""

    def __init__(self, facts: dict[str, dict], library: dict[str, dict]):
        """facts: IMDb id → OMDb's answer. library: IMDb id → {"shelf": one of SHELVES, "rating": 1 to 10 or None}."""
        self.titles = {i: Title(i, o) for i, o in sorted({**facts, **KNOWN}.items())}
        self.library = {i: m for i, m in sorted(library.items()) if i in self.titles and m.get("shelf") in SHELVES}
        self.loved = [i for i, m in self.library.items() if m["shelf"] == LOVED]
        self.disliked = [i for i, m in self.library.items() if m["shelf"] == DISLIKED]
        self.ignored = [i for i, m in self.library.items() if m["shelf"] == IGNORED]
        self.judged = len(self.loved) + len(self.disliked)
        self.trust = "sure" if self.judged >= SURE else "fair" if self.judged >= ROUGH else "rough"
        self.ready = len(self.loved) >= LEAST_LOVED
        self.scores: dict[str, int] = {}
        self.accuracy: float | None = None
        if self.ready:
            self._learn()

    def _learn(self) -> None:
        ids = list(self.titles)
        others = sorted((i for i in ids if i not in self.library), key=_steady)
        self.stories = _Stories(self.titles)
        # "Okay" and "below par" teach nothing here: measured over six splits, either way of counting them made the fit worse.
        marks = {**dict.fromkeys(self.loved, 1), **dict.fromkeys(self.disliked, 0)}
        # With few dislikes, titles that do not interest the user and ordinary ones stand in for the missing ones.
        lacking = max(0, 15 - len(self.disliked))
        stand_in = (self.ignored + others)[:max(lacking * 2, 0) and max(lacking * 2, min(len(self.loved), 60))]
        background = others[:BACKGROUND]

        def facts(train: dict[str, int], ask: list[str], trees: int) -> np.ndarray:
            return _facts(self.titles, {**train, **dict.fromkeys(stand_in, 0)}, ask, trees)

        def story(train: dict[str, int]):
            loved = {i: _rating_weight(self.library[i].get("rating")) for i, v in train.items() if v}
            against = {**dict.fromkeys(background, .5), **dict.fromkeys(self.ignored, 3.0), **{i: 3.0 for i, v in train.items() if not v}}
            if not against:
                return None
            return self.stories.learn(loved, against)

        def tell(model) -> np.ndarray:
            return self.stories.project(model[0], model[1]) if model else np.zeros(len(ids))
        self.marks, self.ledger = marks, _people_ledger(self.titles, marks)
        f_all = facts(marks, ids, TREES)
        self.model = story(marks)
        s_all = tell(self.model)
        # Every loved and disliked title is also judged by engines that never saw it, to place the scale and to measure honesty.
        order = sorted(marks, key=_steady)
        folds = 5 if len(order) >= 25 else 3
        f_out, s_out = {}, {}
        for k in range(folds):
            asked = order[k::folds]
            train = {i: v for i, v in marks.items() if i not in set(asked)}
            if sum(train.values()) < 2:
                continue
            f_out.update(zip(asked, facts(train, asked, TREES // 2)))
            told = tell(story(train))
            s_out.update((i, told[self.stories.row[i]]) for i in asked)
        self.story_side = s_all
        bands = np.array([_band(self.titles[i].votes) for i in ids])
        common = np.array([i not in self.library for i in ids])
        if common.sum() < 30:
            common[:] = True
        bare = np.array([i in KNOWN for i in ids])
        spread = {}
        for kind in (True, False):          # a title without a plot is set beside others without one
            peers = s_all[common & (bare == kind)]
            peers = peers if len(peers) >= 20 else s_all[common]
            spread[kind] = (peers.mean() - (FAMOUS if kind else 0) * (peers.std() or 1.0), peers.std() or 1.0)

        def level(values: np.ndarray, which: list[str]) -> np.ndarray:
            return np.array([(v - spread[i in KNOWN][0]) / spread[i in KNOWN][1] for v, i in zip(values, which)])
        z = STORY_WEIGHT * level(s_all, ids) + FACTS_WEIGHT * _by_band(f_all, bands, f_all[common], bands[common])
        judged = [i for i in order if i in f_out]
        zo = dict(zip(judged, STORY_WEIGHT * level(np.array([s_out[i] for i in judged]), judged) + FACTS_WEIGHT * _by_band(
            np.array([f_out[i] for i in judged]), np.array([_band(self.titles[i].votes) for i in judged]), f_all[common], bands[common])))
        self._scale(zo, marks, z[common & ~bare] if (common & ~bare).sum() >= 100 else z[common] - STORY_WEIGHT * FAMOUS)
        final = 100 / (1 + np.exp(-(self.a * z + self.b)))
        for i in judged:                    # a title in the library shows what was said of it unseen, not its own echo
            final[self.stories.row[i]] = 100 / (1 + math.exp(-(self.a * zo[i] + self.b)))
        self.scores = {i: int(round(v)) for i, v in zip(ids, final)}
        up, down = [zo[i] for i in judged if marks[i]], [zo[i] for i in judged if not marks[i]]
        if len(up) >= 10 and len(down) >= 10:
            self.accuracy = sum((u > d) + .5 * (u == d) for u in up for d in down) / (len(up) * len(down))

    def _scale(self, zo: dict[str, float], marks: dict[str, int], common: np.ndarray) -> None:
        """The middle loved title lands at 72 and the middle disliked one at 35. Until the library has enough of both, the ordinary
        titles place the scale: their middle at 47, and about one in eight of them at 80 or more."""
        middle, high = np.percentile(common, [50, TOP_SHARE])
        a = (_logit(TOP) - _logit(ORDINARY)) / max(.3, high - middle)
        b = _logit(ORDINARY) - a * middle
        loved, down = [v for i, v in zo.items() if marks[i]], [v for i, v in zo.items() if not marks[i]]
        if loved and down and np.median(loved) - np.median(down) > .3:
            trust = min(OWN, len(loved) / SETTLED[0], len(down) / SETTLED[1])
            own = (_logit(ANCHOR_LOVED) - _logit(ANCHOR_DISLIKED)) / float(np.median(loved) - np.median(down))
            own = min(own, STEEPEST * a)
            b = (1 - trust) * b + trust * (_logit(ANCHOR_LOVED) - own * float(np.median(loved)))
            a = (1 - trust) * a + trust * own
        self.a, self.b = float(a), float(b)

    # ------------------------------------------------------------------------------------------------------------ reasons

    def why(self, i: str) -> dict:
        """What speaks for and against a title, from the user's own library: facts only, put into words by the page."""
        if not self.ready or i not in self.titles:
            return {"for": [], "against": []}
        t, good, bad = self.titles[i], [], []
        marks, ledger = self.marks, self.ledger
        for kind, _, _ in PEOPLE:
            for name in t.people[kind]:
                hits = [loved for o, loved in ledger.get((kind, name), ()) if o != i]
                if hits:
                    share = sum(hits) / len(hits)
                    item = {"kind": kind, "name": name, "loved": sum(hits), "of": len(hits)}
                    weight = {"director": 3.0, "writer": 2.0, "actor": 1.0}[kind] * math.sqrt(len(hits))
                    if share >= .7:
                        good.append((weight, item))
                    elif share <= .4:
                        bad.append((weight, item))
        middle = len(self.loved) / max(1, len(marks))
        for g in t.genres:
            hits = [v for o, v in marks.items() if g in self.titles[o].genres and o != i]
            if len(hits) >= 5:
                lift = (sum(hits) + 5 * middle) / (len(hits) + 5) - middle
                item = {"kind": "genre", "name": g, "loved": sum(hits), "of": len(hits)}
                if lift > .04:
                    good.append((1 + 12 * lift, item))
                elif lift < -.06:
                    bad.append((1 + 12 * -lift, item))
        near = self.stories.near(i, self.loved)[:1]
        if near:
            good.append((2.2 * near[0][0] + .6, {"kind": "near", "id": near[0][1], "name": self.titles[near[0][1]].name}))
        near = self.stories.near(i, self.disliked)[:1]
        if near:
            bad.append((2.2 * near[0][0] + .3, {"kind": "near", "id": near[0][1], "name": self.titles[near[0][1]].name}))

        def best(found):
            out, kinds, names = [], defaultdict(int), set()
            for _, item in sorted(found, key=lambda x: (-x[0], x[1]["name"])):
                if kinds[item["kind"]] < 2 and len(out) < 4 and item["name"] not in names:      # one who wrote and directed is named once
                    kinds[item["kind"]] += 1
                    names.add(item["name"])
                    out.append(item)
            return out
        return {"for": best(good), "against": best(bad)}

    def lenses(self, i: str) -> dict:
        """The parts of one title's reading, each from 0 to 100, or None when nothing is known for it: its words, its closest
        stories, its genres and the people behind it."""
        if not self.ready or i not in self.titles:
            return {}
        t, n, stories = self.titles[i], self.stories.row[i], self.stories
        share = (len(self.loved) + 1) / (len(self.marks) + 2)
        out = {"words": None, "near": None, "genres": None, "people": None}
        if t.words and self.model:
            own = slice(stories.starts[n], stories.starts[n + 1])
            weight = stories.values[own] * self.model[0][stories.cols[own]]
            names = {k: w for w, k in stories.word.items()}
            peers = np.sort(self.story_side[[stories.row[o] for o in stories.ids if self.titles[o].words]])
            order = np.argsort(-weight)
            out["words"] = {"percent": int(round(100 * np.searchsorted(peers, self.story_side[n]) / len(peers))),
                            "pull": [names[int(stories.cols[own][k])] for k in order[:5] if weight[k] > 0],
                            "push": [names[int(stories.cols[own][k])] for k in order[::-1][:3] if weight[k] < 0]}
        loved, down = stories.near(i, self.loved)[:3], stories.near(i, self.disliked)[:2]
        if loved:
            up, low = max(loved[0][0], 0), max(down[0][0], 0) if down else 0
            # without a plot only the kind of story is compared
            out["near"] = {"percent": int(round(100 * (up + .05) / (up + low + .1))), "plot": bool(t.words),
                           "loved": [self.titles[o].name for _, o in loved], "disliked": [self.titles[o].name for _, o in down]}
        kinds = []
        for g in t.genres:
            hits = [v for o, v in self.marks.items() if g in self.titles[o].genres and o != i]
            kinds.append({"name": g, "of": len(hits), "percent": int(round(100 * (sum(hits) + 3 * share) / (len(hits) + 3)))})
        told = [k["percent"] for k in kinds if k["of"]]
        if told:
            out["genres"] = {"percent": int(round(sum(told) / len(told))), "each": kinds}
        people = []
        for kind, _, _ in PEOPLE:
            for name in t.people[kind]:
                hits = [loved for o, loved in self.ledger.get((kind, name), ()) if o != i]
                if hits and name not in [p["name"] for p in people]:
                    people.append({"kind": kind, "name": name, "loved": sum(hits), "of": len(hits)})
        if people:
            hits, of = sum(p["loved"] for p in people), sum(p["of"] for p in people)
            out["people"] = {"percent": int(round(100 * (hits + 2 * share) / (of + 2))), "each": people[:5]}
        return out

    def taste(self) -> dict:
        """The fingerprint for the home page: genres that draw and repel, the people behind the loved titles."""
        marks = {**dict.fromkeys(self.loved, 1), **dict.fromkeys(self.disliked, 0)}
        genres = []
        for g in GENRES:
            hits = [v for i, v in marks.items() if g in self.titles[i].genres]
            if hits:
                genres.append({"name": g, "loved": sum(hits), "disliked": len(hits) - sum(hits)})
        directors = [{"name": n, "loved": sum(v for _, v in h), "of": len(h)}
                     for (k, n), h in _people_ledger(self.titles, marks).items() if k == "director" and sum(v for _, v in h) >= 2]
        directors.sort(key=lambda d: (-d["loved"], d["of"], d["name"]))
        return {"genres": genres, "directors": directors[:12]}
