"""CI only: opens the built app as a user would, teaches it a taste, closes it, and looks at what it left on the disk.

    python tools/window_check.py <the built program> <folder for the pictures>

No service is asked but once, with a false key. The viewer behind the pictures is invented (tests/pretend.py).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MAC = sys.platform == "darwin"
sys.stdout.reconfigure(encoding="utf-8")
if not os.environ.get("CI"):
    sys.exit("This check runs on a cloud machine only.")
PROGRAM, PICTURES = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
PICTURES.mkdir(parents=True, exist_ok=True)
WORK = Path(tempfile.mkdtemp())
LOOK = "({lang: document.documentElement.lang, dir: document.documentElement.dir, page: document.querySelector('.view.active').dataset.page," \
       " loved: document.getElementById('stat-loved').textContent, over: document.documentElement.scrollWidth - innerWidth," \
       " wide: innerWidth, high: innerHeight, font: document.fonts.check('700 16px Cairo'), note: !document.getElementById('teach-note').hidden})"
GO = "(document.querySelector('[data-view=%s]').click(), 1)"


def environment(data: Path) -> dict:
    return os.environ | {"CINEMA_TASTE_DATA": str(data)}


def log(data: Path) -> str:
    file = data / "logs" / "cinema-taste-desktop.log"
    return file.read_text(encoding="utf-8") if file.exists() else ""


def use(data: Path, steps: list, during=None) -> list:
    """One opening of the app: the answers of its steps."""
    talk = Path(tempfile.mkdtemp(dir=WORK))
    (talk / "steps.json").write_text(json.dumps(steps), encoding="utf-8")
    began = time.time()
    app = subprocess.Popen([str(PROGRAM), "--check", str(talk)], env=environment(data))
    try:
        if during:
            during(app)
        code = app.wait(240)
    except subprocess.TimeoutExpired:
        code = "never closed"
    finally:
        app.poll() is None and app.kill()
    for picture in talk.glob("*.png"):
        shutil.copy(picture, PICTURES / picture.name)
    answers = json.loads((talk / "results.json").read_text(encoding="utf-8")) if (talk / "results.json").exists() else [{"error": "no results"}]
    print(f"{time.time() - began:.1f} s", json.dumps(answers, ensure_ascii=False)[:900], flush=True)
    failed = code != 0 or any(isinstance(a, dict) and "error" in a for a in answers)
    if failed:
        stacks = talk / "stacks.txt"
        print("code", code, "\nstacks", stacks.read_text(encoding="utf-8") if stacks.exists() else "", "\nlog", log(data)[-4000:])
    assert not failed, (code, answers)
    assert "Traceback" not in log(data), log(data)[-3000:]
    assert not (data / "session.json").exists(), "the closed app left its address behind"
    return answers


def started(data: Path) -> subprocess.Popen:
    """The app opened without the check, as a user opens it."""
    (data / "session.json").unlink(missing_ok=True)
    app = subprocess.Popen([str(PROGRAM)], env=environment(data))
    end = time.time() + 60
    while time.time() < end and not (data / "session.json").exists():
        time.sleep(.5)
    time.sleep(8)
    assert app.poll() is None, log(data)[-3000:]
    return app


if not MAC:          # the mouse out of the window: no tooltip in the pictures
    import ctypes
    ctypes.windll.user32.SetCursorPos(5, 5)

# 1. Without a window: every part is inside, a taste is learned, the computer's own vault works, both services refuse a false key.
alone = WORK / "alone"
alone.mkdir()
code = subprocess.run([str(PROGRAM), "--selftest", "--online"], env=environment(alone), timeout=180).returncode
told = json.loads((alone / "selftest.json").read_text(encoding="utf-8"))
print(told, flush=True)
assert code == 0 and told["ok"] and told["online"] and ("macOS" if MAC else "Windows") in told["keys"], told

# 2. The first opening: English, nothing judged yet; thirty answers given by pressing the buttons; the fit appears by itself.
data = WORK / "data"
ANSWER = """(() => { const cards = [...document.querySelectorAll('#known-rows .new-card')].slice(0, 30);
  for (const c of cards) { const g = c.querySelector('.new-meta').textContent;
    c.querySelector('.five-' + (/Crime|Mystery/.test(g) ? 'loved' : /Comedy|Animation|Romance/.test(g) ? 'disliked' : 'unseen')).click(); }
  return cards.length; })()"""
second = {}


def start_again(app):
    """While the window is open: a second start ends by itself and leaves the first one alone."""
    time.sleep(12)
    second["code"] = subprocess.run([str(PROGRAM)], env=environment(data), timeout=60).returncode
    second["first lives"] = app.poll() is None


first = use(data, [
    {"js": LOOK, "picture": "01-first-start", "wait": 1.5},
    {"js": "(document.getElementById('teach-note-go').click(), 1)", "until": "document.querySelectorAll('#known-rows .new-card').length > 20", "wait": .8},
    {"js": ANSWER, "until": "document.querySelectorAll('#known-rows .five.on').length >= 20", "wait": 2},
    {"js": "1", "until": "document.querySelector('#known-rows .new-score')", "wait": 10, "picture": "02-known"},
    {"js": GO % "home", "wait": 1}, {"js": LOOK}], start_again)
assert (first[0]["lang"], first[0]["page"], first[0]["note"]) == ("en", "home", True) and first[0]["over"] <= 0 and first[0]["font"], first[0]
assert first[2] == 30 and int(first[5]["loved"]) >= 5 and second == {"code": 0, "first lives": True}, (first, second)

# 3. The second opening: the answers are there; Arabic is kept for the third.
again = use(data, [{"js": LOOK}, {"js": "(document.getElementById('switch-lang').click(), 1)", "until": "document.documentElement.lang === 'ar'", "wait": 1}, {"js": LOOK}])
assert again[0]["loved"] == first[5]["loved"] and again[2]["dir"] == "rtl" and again[2]["over"] <= 0, again
third = use(data, [{"js": LOOK}])[0]
assert (third["lang"], third["loved"]) == ("ar", again[0]["loved"]), third

# 4. A full library, every section in both languages: the pictures for the app's page and its video.
full = WORK / "full"
full.mkdir()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
os.environ["CINEMA_TASTE_KEYS"] = "memory"          # the invented keys stay out of this machine's vault
import pretend  # noqa: E402
from ct.service import Service  # noqa: E402
from ct.store import Store  # noqa: E402
pretend.begin()
filled = Service(Store(full))
pretend.viewer(filled, 210)
filled._learn_now.set()
filled._fetch_now.set()
end = time.time() + 90
while time.time() < end and (filled.learning or filled._wants_facts() or filled._wants_shown() or not filled.store.data["new"]["at"]):
    time.sleep(.5)
time.sleep(1)
filled.stop()
filled.store.save()
steps = [{"js": "1", "until": "document.querySelector('#fp-liked').children.length > 2", "wait": 8}]
SECTIONS = ("home", "add", "predict", "watchlist", "wanted", "newworks", "library", "archive", "settings")
for lang in ("en", "ar"):
    if lang == "ar":
        steps.append({"js": "(document.getElementById('switch-lang').click(), 1)", "until": "document.documentElement.lang === 'ar'"})
    for number, view in enumerate(SECTIONS, 3):
        steps.append({"js": GO % view, "wait": 1.2, "picture": f"{number:02}-{view}-{lang}"})
        steps.append({"js": LOOK})
for row in use(full, steps):
    assert not isinstance(row, dict) or row["over"] <= 0, row
del os.environ["CINEMA_TASTE_KEYS"]
assert len(list(PICTURES.glob("*.png"))) == 2 + 2 * len(SECTIONS), sorted(p.name for p in PICTURES.iterdir())

# 5. Closed by the user's own hand: the window's X, or Quit on a Mac.
app = started(data)
if MAC:
    from AppKit import NSRunningApplication
    running = NSRunningApplication.runningApplicationWithProcessIdentifier_(app.pid)
    assert running and running.terminate()
else:
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    handle = user32.FindWindowW(None, "Cinema Taste")
    assert handle, "no window called Cinema Taste"
    window, room = wintypes.RECT(), wintypes.RECT()
    user32.GetWindowRect(handle, ctypes.byref(window))
    user32.SystemParametersInfoW(0x30, 0, ctypes.byref(room), 0)          # the screen without its taskbar
    place = [(r.left, r.top, r.right, r.bottom) for r in (window, room)]
    print("window and room", place)
    assert window.bottom <= room.bottom and window.right <= room.right and window.top >= room.top, place
    user32.PostMessageW(handle, 0x10, 0, 0)          # WM_CLOSE
assert app.wait(40) == 0

# 6. A running copy is closed by --quit.
app = started(data)
assert subprocess.run([str(PROGRAM), "--quit"], env=environment(data), timeout=60).returncode == 0
assert app.wait(40) == 0
print("the window opens, learns, keeps and closes")
