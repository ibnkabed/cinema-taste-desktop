"""The engine: answers about the known titles alone must be enough, and every answer must move the numbers."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from ct.anticipation import Anticipation, shown, signs  # noqa: E402
from ct.engine import KNOWN, Fit  # noqa: E402


def taste(count: int) -> dict:
    """An invented viewer who loves crime and mystery and dislikes animation and romance."""
    out = {}
    for i, o in KNOWN.items():
        genres = o["Genre"]
        liked = "Crime" in genres or "Mystery" in genres
        if liked != ("Animation" in genres or "Romance" in genres):
            out[i] = {"shelf": "loved" if liked else "disliked", "rating": None}
        if len(out) == count:
            break
    return out


class Known(unittest.TestCase):
    def test_five_hundred_bare_titles(self):
        self.assertEqual(len(KNOWN), 500)
        for i, o in KNOWN.items():
            self.assertRegex(i, r"^tt\d{7,10}$")
            self.assertTrue(o["Title"] and o["Year"] and o["Genre"], i)
            self.assertFalse({"Plot", "Ratings", "imdbRating", "Poster", "Metascore"} & set(o), i)

    def test_series_come_early(self):
        self.assertGreaterEqual(sum(KNOWN[i]["Type"] == "series" for i in list(KNOWN)[:20]), 5)


class Learning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library = taste(120)
        cls.fit = Fit({}, cls.library)

    def test_learns_without_any_fetched_fact(self):
        rest = [i for i in KNOWN if i not in self.library]
        def middle(genre, without):
            found = sorted(self.fit.scores[i] for i in rest if genre in KNOWN[i]["Genre"] and not any(w in KNOWN[i]["Genre"] for w in without))
            return found[len(found) // 2]
        self.assertEqual(set(self.fit.scores), set(KNOWN))
        self.assertGreater(middle("Crime", ("Animation", "Romance")), middle("Animation", ("Crime", "Mystery")) + 20)

    def test_same_library_same_numbers(self):
        self.assertEqual(Fit({}, dict(reversed(self.library.items()))).scores, self.fit.scores)

    def test_one_more_answer_moves_them(self):
        more = {**self.library, next(i for i in KNOWN if i not in self.library): {"shelf": "disliked", "rating": None}}
        after = Fit({}, more).scores
        self.assertGreater(sum(after[i] != v for i, v in self.fit.scores.items()), 100)

    def test_says_how_far_to_trust_it(self):
        self.assertEqual([Fit({}, taste(n)).trust for n in (20, 90, 160)], ["rough", "fair", "sure"])

    def test_silent_before_five_loved(self):
        fit = Fit({}, {"tt0111161": {"shelf": "loved", "rating": 10}})
        self.assertFalse(fit.ready)
        self.assertEqual(fit.scores, {})


class Forward(unittest.TestCase):
    def test_stories_that_call(self):
        space = "A lone astronaut crosses deep space to find a lost station and its silent crew"
        cook = "Two bakers compete in a village cooking contest before a summer wedding"
        facts = {f"tt{n:07}": {"Title": str(n), "Year": "2024", "Type": "movie", "Genre": "Sci-Fi" if n % 2 else "Comedy", "Plot": space if n % 2 else cook}
                 for n in range(1, 61)}
        marks = {i: "forward" if int(i[2:]) % 2 else "not" for i in list(facts)[:40]}
        a = Anticipation(facts, {}, marks)
        self.assertTrue(a.ready and a.own)
        self.assertGreaterEqual(a.scores["tt0000059"], 50)
        self.assertLess(a.scores["tt0000060"], 50)

    def test_silent_when_nothing_was_said(self):
        self.assertFalse(Anticipation({}, {}).ready)
        self.assertFalse(Anticipation({}, {}).chosen)

    def test_who_decides_first(self):
        self.assertTrue(shown("forward", 5, 5))
        self.assertFalse(shown("not", 99, 99))
        self.assertFalse(shown(None, 39, 95))
        self.assertTrue(shown(None, 60, 20))
        self.assertTrue(shown(None, 50, 70))
        self.assertFalse(shown(None, None, 69))
        self.assertFalse(shown(None, 90, None, {"budget": 5e6}))
        self.assertTrue(shown(None, 45, None, {"budget": 2e8}))
        self.assertTrue(shown(None, 10, None, {"mine": True}))
        self.assertEqual(signs({"visits": 150_000, "sources": 60}), ["buzz", "coverage"])


if __name__ == "__main__":
    unittest.main()
