"""What the page asks for, on invented services and an invented viewer."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

os.environ["CINEMA_TASTE_KEYS"] = "memory"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pretend  # noqa: E402
from ct import keys, web  # noqa: E402
from ct.engine import KNOWN  # noqa: E402
from ct.errors import UserError  # noqa: E402
from ct.server import build  # noqa: E402
from ct.service import Service  # noqa: E402
from ct.store import Store  # noqa: E402

IDS = list(KNOWN)


class Base(unittest.TestCase):
    linked, viewed = True, 0

    def setUp(self):
        pretend.begin(self.linked)
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.folder = Path(box.name)
        self.s = Service(Store(self.folder), background=False)

    def view(self, count=90):
        pretend.viewer(self.s, count)
        self.s.learn()
        return self.s.do_state({})

    def fails(self, code, command, **body):
        with self.assertRaises(UserError) as caught:
            getattr(self.s, "do_" + command)(body)
        self.assertEqual(caught.exception.code, code)
        return caught.exception.details


class NoKeys(Base):
    linked = False

    def test_answers_alone_give_every_known_title_a_fit_and_call_no_service(self):
        told = self.view()
        self.assertTrue(told["engine"]["ready"])
        self.assertTrue(all(w["score"] is not None for w in self.s.do_known({})["works"]))
        self.assertEqual(pretend.calls, [])

    def test_each_answer_goes_to_its_place_and_can_be_taken_back(self):
        for n, said in enumerate(("loved", "okay", "below", "disliked")):
            told = self.s.do_answer({"id": IDS[n], "answer": said})
            self.assertEqual([w["const"] for w in told["library"][said]], [IDS[n]])
            self.assertEqual(told["answers"][IDS[n]], said)
        told = self.s.do_answer({"id": IDS[5], "answer": "unseen"})
        self.assertEqual([w["const"] for w in told["watch"]], [IDS[5]])
        told = self.s.do_answer({"id": IDS[0], "answer": None})
        self.assertNotIn(IDS[0], told["answers"])
        self.assertEqual(told["library"]["loved"], [])

    def test_unseen_titles_follow_their_fit(self):
        told = self.view()
        want = {w["const"] for w in told["wanted"]}
        self.assertTrue(told["watch"] and told["archive"])
        self.assertTrue(all(w["score"] >= 60 or w["const"] in want for w in told["watch"]))
        self.assertTrue(all(w["score"] < 60 for w in told["archive"]))
        low = told["archive"][-1]["const"]
        told = self.s.do_restore({"id": low})
        self.assertIn(low, [w["const"] for w in told["watch"]])

    def test_search_finds_what_is_here_and_asks_for_a_key_otherwise(self):
        self.assertEqual(self.s.do_search({"title": "dark knight"})["only"], "here")
        self.assertEqual(self.fails("no_key", "search", title="Quiet Informant")["provider"], "omdb")
        self.fails("short", "search", title="a")
        self.fails("no_key", "scan")

    def test_rating_stays_between_one_and_ten(self):
        self.fails("rating", "answer", id=IDS[0], answer="loved", rating=11)
        told = self.s.do_answer({"id": IDS[0], "answer": "loved", "rating": 9})
        self.assertEqual(told["library"]["loved"][0]["rating"], 9)
        self.assertIsNone(self.s.do_answer({"id": IDS[0], "answer": "okay", "rating": 9})["library"]["okay"][0]["rating"])


class Linked(Base):
    def test_a_found_title_is_read_added_and_moved_only_on_a_yes(self):
        self.view()
        found = self.s.do_search({"title": "quiet"})["results"][0]
        work = self.s.do_work({"id": found["const"]})["work"]
        self.assertEqual((work["title"], work["imdb"], work["critics"]), ("The Quiet Informant", 8.1, 84))
        told = self.s.do_analyze({"id": found["const"]})
        self.assertGreaterEqual(told["work"]["score"], 60)
        self.assertNotIn(found["const"], self.s.store.data["facts"])           # only looked at
        told = self.s.do_add({"id": found["const"], "to": "loved", "rating": 8})
        self.assertEqual([w["rating"] for w in told["library"]["loved"] if w["const"] == found["const"]], [8])
        self.assertEqual(self.fails("duplicate", "add", id=found["const"], to="watch")["at"], "loved")
        self.fails("same", "add", id=found["const"], to="loved", rating=8)
        told = self.s.do_add({"id": found["const"], "to": "watch", "move": True})
        self.assertIn(found["const"], [w["const"] for w in told["watch"]])

    def test_the_same_viewer_likes_one_new_title_and_not_the_other(self):
        self.view()
        score = lambda i: self.s.do_analyze({"id": i})["work"]["score"]  # noqa: E731
        self.assertGreater(score("tt9900002"), score("tt9900003") + 20)

    def test_scan_sorts_what_is_new(self):
        self.view()
        new = self.s.do_scan({})["new"]
        place = {w["const"]: part for part in ("picked", "watching", "soon") for w in new[part]}
        self.assertEqual(place["tt9900001"], "picked")
        self.assertEqual(place["tt9900003"], "watching")
        self.assertEqual(place["tt9900006"], "soon")
        self.assertEqual(place["tt9900004"], "picked")
        self.assertTrue(next(w for w in new["picked"] if w["const"] == "tt9900002")["cinema"])

    def test_nothing_of_tmdb_reaches_the_engine(self):
        self.view()
        self.s.do_scan({})
        before = dict(self.s.fit.scores)
        for told in self.s.store.data["shown"].values():
            told.update(budget=1, revenue=9e9, demand=9999, genres=["Romance"], where=["Nowhere"], title="Another")
        self.s.learn()
        self.assertEqual(before, self.s.fit.scores)

    def test_keys_are_checked_and_never_told(self):
        self.assertEqual(self.fails("bad_key", "link", provider="omdb", key="wrong")["provider"], "omdb")
        told = self.s.do_link({"provider": "omdb", "key": "http://www.omdbapi.com/?i=tt3896198&apikey=abc12345"})
        self.assertEqual(keys.get("omdb"), "abc12345")
        self.assertTrue(told["linked"]["omdb"])
        everything = json.dumps(told) + json.dumps(self.s.do_export({})) + (self.folder / "library.json").read_text() if (self.folder / "library.json").exists() else json.dumps(told)
        self.assertNotIn("abc12345", everything)
        self.assertFalse(self.s.do_link({"provider": "omdb", "key": ""})["linked"]["omdb"])

    def test_a_service_that_stops_is_named_and_the_titles_here_still_answer(self):
        pretend.mood["omdb"] = "offline"
        self.assertEqual(self.s.do_search({"title": "dark knight"})["why"], "offline")
        self.assertEqual(self.fails("offline", "search", title="nothing here")["provider"], "omdb")
        pretend.mood["omdb"] = "limit"
        self.assertFalse(self.s._batch("omdb", [IDS[0]], self.s._get_facts, 1))
        self.assertEqual(self.s.refused, {"omdb": "limit"})

    def test_an_address_with_a_key_never_shows_in_an_error(self):
        pretend.mood["omdb"] = "offline"
        try:
            web.facts(IDS[0])
        except UserError as error:
            self.assertNotIn("invented", repr(error) + repr(error.details))
            self.assertTrue(error.__suppress_context__)


class Files(Base):
    CSV = ('\ufeffConst,Your Rating,Date Rated,Title,Title Type,IMDb Rating,Runtime (mins),Year,Genres,Num Votes,Directors\n'
           'tt0468569,9,2024-01-01,The Dark Knight,Movie,9.0,152,2008,"Action, Crime",2900000,Christopher Nolan\n'
           'tt8888881,6,2024-01-01,Some Film,Movie,6.1,99,2011,Drama,900,A B\n'
           'tt8888882,3,2024-01-01,Bad Series,TV Series,5.1,40,2012,Comedy,900,\n'
           'tt8888883,,2024-01-01,Later,Movie,7.1,90,2013,Drama,900,A B\n'
           'tt8888884,8,2024-01-01,An Episode,TV Episode,8.1,40,2012,Drama,900,A B\n')

    def test_a_list_from_imdb(self):
        told = self.s.do_batch({"text": self.CSV})
        self.assertEqual((told["add"], told["summary"]["skip"]), (4, 1))
        told = self.s.do_batch_keep({"batch": told["batch"]})
        self.assertEqual(told["added"], 4)
        self.assertEqual({k: len(v) for k, v in told["library"].items() if v}, {"loved": 1, "okay": 1, "disliked": 1})
        self.assertEqual([w["title"] for w in told["watch"]], ["Later"])
        self.assertEqual(self.s.do_batch({"text": self.CSV})["add"], 0)
        self.fails("bad_list", "batch", text="a,b\n1,2")

    def test_export_import_and_wipe(self):
        self.view(40)
        saved = self.s.do_export({})["file"]
        self.assertNotIn("shown", saved)
        before = self.s.do_state({})["summary"]
        told = self.s.do_wipe({})
        self.assertEqual((told["summary"]["told"], told["linked"]), (0, {"omdb": False, "tmdb": False}))
        self.assertEqual(self.s.do_import({"file": saved})["summary"], before)
        self.fails("bad_file", "import", file={"format": 7})
        self.assertEqual(Service(Store(self.folder), background=False).do_state({})["summary"], before)

    def test_a_damaged_file_is_set_aside(self):
        (self.folder / "library.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(Store(self.folder).data["shelf"], {})
        self.assertEqual(len(list(self.folder.glob("library-unreadable-*.json"))), 1)


class Page(Base):
    def test_only_the_page_reaches_the_commands(self):
        server = build(self.s, "secret", 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        root = f"http://127.0.0.1:{server.server_address[1]}"

        def ask(path, body=None, **headers):
            try:
                with urllib.request.urlopen(urllib.request.Request(root + path, data=body, headers=headers)) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as error:
                with error:
                    return error.code, error.read()
        status, page = ask("/")
        self.assertEqual(status, 200)
        self.assertNotIn(b"{{", page)
        self.assertEqual(ask("/static/cinema.js")[0], 200)
        self.assertEqual(ask("/static/fonts/cairo-arabic.woff2")[0], 200)
        self.assertEqual(ask("/static/..%2fct%2fkeys.py")[0], 404)
        self.assertEqual(ask("/", Host="evil.example")[0], 403)
        self.assertEqual(ask("/api/state", b"{}")[0], 403)
        self.assertEqual(ask("/api/state", b"{}", **{"x-ct": "secret"})[0], 200)
        self.assertEqual(ask("/api/nothing", b"{}", **{"x-ct": "secret"})[0], 404)
        self.assertEqual(json.loads(ask("/api/search", b'{"title":"x"}', **{"x-ct": "secret"})[1]), {"error": "short"})

    def test_only_known_sites_open(self):
        self.fails("not_found", "open", url="https://evil.example/")
        self.fails("not_found", "open", url="http://www.imdb.com/")


if __name__ == "__main__":
    unittest.main()
