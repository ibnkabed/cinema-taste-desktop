"""`--check <folder>`: the build's own check. It opens the real window, does what steps.json there says, one step after the
other, and writes results.json and the pictures beside it. A step is {"js", "until", "wait", "picture"}: code to run, a
condition to wait for, seconds, a picture's name. The code runs as it is: the page's own policy forbids eval()."""
from __future__ import annotations

import faulthandler
import json
import time
from pathlib import Path


def run(window, folder: str) -> None:
    where, results = Path(folder), []
    steps = json.loads((where / "steps.json").read_text(encoding="utf-8"))
    stacks = open(where / "stacks.txt", "w", encoding="utf-8")
    ask = lambda js: window.window.run_js(f"JSON.stringify((() => {{ try {{ return {js} ?? null; }} catch (e) {{ return {{error: String(e)}}; }} }})())")  # noqa: E731

    def answer(js: str):
        told = ask(js)
        for _ in range(2):              # one of the two systems hands the text on inside another text
            if isinstance(told, str):
                try:
                    told = json.loads(told)
                except ValueError:
                    break
        return told

    def until(js: str, seconds: float = 40) -> None:
        end = time.time() + seconds
        while answer(f"!!({js})") is not True:
            if time.time() > end:
                raise TimeoutError(js)
            time.sleep(.25)
    faulthandler.dump_traceback_later(25, file=stacks)          # where a window that never shows stands
    try:
        until("document.body && document.body.dataset.ready")
        faulthandler.cancel_dump_traceback_later()
        for step in steps:
            told = answer(step["js"]) if step.get("js") else None
            if step.get("until"):
                until(step["until"])
            time.sleep(step.get("wait", .3))
            if step.get("picture"):
                target = where / f"{step['picture']}.png"
                window.system.picture(window.window, str(target))
                for _ in range(40):
                    if target.exists():
                        break
                    time.sleep(.25)
            results.append(told)
    except Exception as error:  # noqa: BLE001
        results.append({"error": f"{error.__class__.__name__}: {error}"})
    (where / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    window.quit()
