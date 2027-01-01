"""Anticipation: does this story call the user, before anyone can say whether it is good?

It is not the fit. The fit asks "would you love it", of titles that are out. This asks "would you choose to watch it", and is the
only number a title carries before its release. A disliked title was still chosen, so it counts here as chosen.

It learns from what the user watched or marked "looking forward" against what they marked "not for me", from the plot and the
genre alone, on this computer. It never enters the fit, and the fit never enters it.

  50   the border between the two: below it a story resembles what does not interest the user
"""
from __future__ import annotations

import bisect
import math
from datetime import date

from .engine import IGNORED, SHELVES, Title, _steady, _Stories, number

LOW, HIGH = 40, 60                  # below the first a title goes under watch, from the second on it is shown
SINCE = 2012                        # older titles would teach the year, not the story
LEAST = 10                          # of each side; with fewer "not for me" marks, ordinary titles stand on that side
ORDINARY = 300
FOLDS = 5
WORTH = 70                          # the fit that shows a new release when anticipation says neither yes nor no
COST, VISITS, DEMAND, SOURCES = 100_000_000, 100_000, 30, 50    # what makes a title worth a place in "Coming soon"


class Anticipation:
    def __init__(self, facts: dict[str, dict], library: dict[str, dict], marks: dict[str, str] | None = None):
        """facts: IMDb id → OMDb's answer. marks: IMDb id → "forward" or "not", said of titles not watched yet."""
        marks = marks or {}
        titles = {i: Title(i, o) for i, o in sorted(facts.items())}
        for t in titles.values():           # the ratings say how good it is, and that is not the question here
            t.side = t.side[:-2] + [0.0, 0.0]
        year = {i: number(str(o.get("Year") or "")[:4]) for i, o in facts.items()}
        told = [i for i in titles if titles[i].words and not math.isnan(year[i]) and year[i] >= SINCE]
        shelf = {i: m.get("shelf") for i, m in library.items() if m.get("shelf") in SHELVES}
        drawn = [i for i in told if marks.get(i) == "forward" or (i in shelf and shelf[i] != IGNORED and marks.get(i) != "not")]
        chosen = set(drawn)
        put_off = [i for i in told if i not in chosen and (marks.get(i) == "not" or shelf.get(i) == IGNORED)]
        ordinary = sorted((i for i in told if i not in shelf and i not in marks), key=_steady)[:ORDINARY]
        self.scores: dict[str, int] = {}
        self.own = len(put_off) >= LEAST    # learned from the user's own "not for me", or only from ordinary titles
        self.chosen = len(drawn) >= LEAST   # enough on the wanted side, whatever the other side holds
        self.ready = self.chosen and (self.own or len(ordinary) >= 100)
        self.accuracy: float | None = None
        if not self.ready:
            return
        stories = _Stories(titles)
        side = {**dict.fromkeys(drawn, 1), **dict.fromkeys(put_off, 0)}
        if not self.own:
            side.update(dict.fromkeys(ordinary, 0))

        def learn(train: list[str]):
            against = {i: 1.0 for i in train if not side[i]}
            if self.own:
                against.update({i: .1 for i in ordinary if i not in side})
            return stories.learn({i: 1.0 for i in train if side[i]}, against)
        order, out = sorted(side, key=_steady), {}
        for k in range(FOLDS):
            asked = order[k::FOLDS]
            inside = set(asked)
            model = learn([i for i in order if i not in inside])
            told_now = stories.project(model[0], model[1]) + model[2]
            out.update((i, float(told_now[stories.row[i]])) for i in asked)
        up, down = sorted(out[i] for i in order if side[i]), sorted(out[i] for i in order if not side[i])

        def place(v: float) -> int:         # its rank on both sides, averaged: the size of a side does not move it
            return int(round(50 * (bisect.bisect_left(up, v) / len(up) + bisect.bisect_left(down, v) / len(down))))
        model = learn(order)
        final = stories.project(model[0], model[1]) + model[2]
        self.scores = {i: place(out.get(i, float(final[stories.row[i]]))) for i in titles if titles[i].words}
        self.accuracy = sum(bisect.bisect_left(down, v) + .5 * (bisect.bisect_right(down, v) - bisect.bisect_left(down, v))
                            for v in up) / (len(up) * len(down))


def signs(work: dict) -> list[str]:
    """What is seen of an unreleased title from outside. Any one of them gives it a place in "Coming soon"."""
    found = ["mine"] if work.get("mine") else []                    # a new season of a series the user loved or found okay
    if (work.get("budget") or 0) >= COST:
        found.append("cost")
    if (work.get("visits") or 0) >= VISITS or (work.get("demand") or 0) >= DEMAND:
        found.append("buzz")
    if (work.get("sources") or 0) >= SOURCES:
        found.append("coverage")
    return found


def shown(mark: str | None, anticipation: int | None, fit: int | None, coming: dict | None = None) -> bool:
    """Shown among the new releases (or, with `coming`, among the coming ones), or kept under watch. The first that speaks decides:
    the user's own mark, then anticipation, then the section's own rule: the fit for what is out, the signs for what is not."""
    if mark in ("forward", "want"):
        return True
    if mark == "not":
        return False
    if coming is not None and not signs(coming):
        return False
    if coming is not None and coming.get("mine"):
        return True
    if anticipation is not None and anticipation < LOW:
        return False
    if coming is not None or (anticipation is not None and anticipation >= HIGH):
        return True
    return fit is not None and fit >= WORTH
