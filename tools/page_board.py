"""The numbers on the board of the app's page (site/board.js), worked out by the app's own engine.

    python tools/page_board.py

The page asks about five groups of five titles. Each of their answers together is a small library; the engine learns from it, and
the board shows the best fits, and the worst one, among well-known titles it was not told about.
"""
import itertools
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from ct.engine import KNOWN, Fit  # noqa: E402

GROUPS = (("The Godfather", "Seven", "GoodFellas", "True Detective", "The Departed"),
          ("Friends", "The Office", "The Big Bang Theory", "How I Met Your Mother", "Modern Family"),
          ("Interstellar", "The Matrix", "Avatar", "Star Wars: Episode IV - A New Hope", "Terminator 2: Judgment Day"),
          ("The Lord of the Rings: The Fellowship of the Ring", "Game of Thrones", "Pirates of the Caribbean: The Curse of the Black Pearl",
           "Harry Potter and the Sorcerer's Stone", "The Hobbit: An Unexpected Journey"),
          ("The Lion King", "Finding Nemo", "Toy Story", "Up", "Ratatouille"))
ROWS, LONGEST = 5, 22
BY_NAME = {o["Title"]: i for i, o in KNOWN.items()}


ASKED = {BY_NAME[t] for g in GROUPS for t in g if t in BY_NAME}
POOL = [i for i, o in KNOWN.items() if i not in ASKED and len(o["Title"]) <= LONGEST]


def best(answers: str) -> list[tuple[str, int]]:
    """What the board shows after these answers: l, d or s (liked, disliked, not seen) for each group."""
    library = {BY_NAME[t]: {"shelf": "loved" if a == "l" else "disliked"} for a, g in zip(answers, GROUPS) if a != "s" for t in g}
    scores = Fit(KNOWN, library).scores
    ranked = sorted(POOL, key=lambda i: -scores[i])
    return [(KNOWN[i]["Title"], scores[i]) for i in ranked[:ROWS - 1] + ranked[-1:]]


def main() -> None:
    lost = [t for g in GROUPS for t in g if t not in BY_NAME]
    assert not lost, lost
    every = ["".join(a) for a in itertools.product("lds", repeat=len(GROUPS)) if "l" in a]
    with ProcessPoolExecutor(4) as workers:
        rows = list(workers.map(best, every, chunksize=8))
    names = list(dict.fromkeys(title for row in rows for title, _ in row))
    board = {a: [n for title, score in row for n in (names.index(title), score)] for a, row in zip(every, rows)}
    (ROOT / "site" / "board.js").write_text("// Made by tools/page_board.py with the app's own engine\nwindow.BOARD = " + json.dumps({"names": names, "of": board}, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    for key in ("ldsss", "sdlss", "dlsss", "ssssl", "lllll", "dslls"):
        print(key, rows[every.index(key)])
    print(len(board), len(names))


if __name__ == "__main__":
    main()
