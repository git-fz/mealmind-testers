#!/usr/bin/env python3
"""Store screenshot set: six scenes, light theme then dark, at the emulator's native
resolution (1080x1920, 9:16 portrait).

Usage: python3 scripts/android/storeshots.py <results dir>

Writes <dir>/light-1-home.png ... <dir>/dark-6-search.png plus the uiautomator dump that was
on screen for each shot, and <dir>/shots.json with, per shot: scene, theme, file, and flags for
a placeholder glyph, loading text, an empty state, or a missing app.

Real state is built first (ingredients in the Kitchen, three planned meals) so no scene can land
on an empty state, and every scene verifies it is looking at the app before it captures. A run
that loses the app stops with a diagnostic instead of writing twelve junk frames.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

APP = "com.cravecast.app"
MAIN = f"{APP}/.MainActivity"
CUISINE_ORDER = ("Punjab", "Uttar Pradesh", "Bengali", "Awadhi", "Mughlai", "Hyderabadi", "Kashmiri", "Bihari")
state = {"n": 0, "dir": "", "theme": "light", "log": [], "shots": [], "diag": [],
         "filled0": False, "consent": False}


def adb(*a, timeout=90):
    return subprocess.run(["adb", *a], capture_output=True, text=True, timeout=timeout)


def decode(value):
    """uiautomator writes astral-plane characters as numeric entities, so an emoji image
    placeholder arrives as &#128031; unless it is decoded."""
    def sub(m):
        try:
            return chr(int(m.group(1)))
        except ValueError:
            return m.group(0)
    value = re.sub(r"&#(\d+);", sub, value or "")
    return value.replace("&amp;", "&").replace("&quot;", '"').replace("&apos;", "'").replace("&lt;", "<").replace("&gt;", ">")


def dump():
    out = ""
    for _ in range(8):
        adb("shell", "uiautomator", "dump", "/sdcard/w.xml")
        out = adb("shell", "cat", "/sdcard/w.xml").stdout
        if out.strip().startswith("<?xml"):
            break
        time.sleep(1.0)
    nodes = []
    for m in re.finditer(r"<node[^>]*>", out):
        tag = m.group(0)

        def attr(n):
            x = re.search(n + r'="([^"]*)"', tag)
            return x.group(1) if x else ""

        b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tag)
        if not b:
            continue
        x1, y1, x2, y2 = (int(v) for v in b.groups())
        nodes.append({"text": decode(attr("text")), "desc": decode(attr("content-desc")), "rid": attr("resource-id"),
                      "cls": attr("class"), "clickable": attr("clickable") == "true",
                      "cx": (x1 + x2) // 2, "cy": (y1 + y2) // 2, "box": (x1, y1, x2, y2)})
    return nodes


def find(pattern, nodes=None, retries=3):
    """Labels sit on child Text nodes that are not themselves clickable, so match anything and
    tap its centre: the touch lands on the parent control."""
    rx = re.compile(pattern, re.I)
    for _ in range(retries):
        for n in (nodes if nodes is not None else dump()):
            if rx.search(n["text"]) or rx.search(n["desc"]) or rx.search(n["rid"]):
                return n
        if nodes is not None:
            break
        time.sleep(1.0)
    return None


def tap(n):
    adb("shell", "input", "tap", str(n["cx"]), str(n["cy"]))
    time.sleep(1.2)


def back():
    adb("shell", "input", "keyevent", "4")
    time.sleep(0.8)


def scroll_down(px=600):
    """Content scroll only: starts and ends well below the status bar so it cannot open the shade."""
    adb("shell", "input", "swipe", "540", str(1200 + px // 2), "540", str(1200 - px // 2), "300")
    time.sleep(0.9)


def scroll_up(px=600):
    adb("shell", "input", "swipe", "540", str(1200 - px // 2), "540", str(1200 + px // 2), "300")
    time.sleep(0.9)


def scroll_to_top(times=3):
    """Swipe down inside the content to return to the top of a list. Safe once the app is
    focused: the gesture starts mid-screen, well below the status bar."""
    ensure_app()
    for _ in range(times):
        adb("shell", "input", "swipe", "540", "700", "540", "1500", "300")
        time.sleep(0.7)


def collapse_shade():
    adb("shell", "cmd", "statusbar", "collapse")


def focused():
    for args in (("dumpsys", "window", "windows"), ("dumpsys", "activity", "activities")):
        out = adb("shell", *args).stdout
        m = re.findall(r"m(?:CurrentFocus|ResumedActivity)=?[=: ]+(?:Window\{[^}]*?\s)?([\w.]+/[\w.$]+)", out)
        if m:
            return m[-1]
    return ""


def ensure_app(tries=4):
    """The app must be the focused window before any tap is meaningful. If it is not, restart it;
    never press back to escape, because that walks out to the launcher and every later tap
    lands on the home screen."""
    for i in range(tries):
        f = focused()
        if f.startswith(APP):
            return True
        state["diag"].append(f"ensure_app {i}: focus={f!r}")
        collapse_shade()
        adb("shell", "am", "start", "-n", MAIN)
        time.sleep(6)
    f = focused()
    state["diag"].append(f"ensure_app gave up: focus={f!r}")
    return f.startswith(APP)


def require_app(where):
    if ensure_app():
        return
    raise SystemExit(f"app not focused at {where}; focus={focused()!r}")


def dismiss_system_dialog():
    n = find(r"^(allow|while using the app|ok)$", retries=1)
    if n:
        tap(n)


def tab(name):
    """The tab bar is missing on a pushed route (a recipe page), so step back once when it is
    absent. Never press back while the bar is there: that would leave the app."""
    if not ensure_app():
        return False
    for attempt in range(3):
        n = find(r"(^|,\s*)" + name + r"$", retries=2)
        if n:
            tap(n)
            time.sleep(1.4)
            return True
        if attempt < 2:
            back()
            time.sleep(1.2)
    return False


def big_placeholder(nodes):
    """An emoji drawn in an image slot: the card image the dish never got. Design emoji in a
    title are small, so only count a glyph that fills a picture-sized box."""
    hits = []
    for n in nodes:
        t = (n["text"] or "").strip()
        if not t or len(t) > 3 or not any(ord(ch) > 0x1F000 for ch in t):
            continue
        w = n["box"][2] - n["box"][0]
        h = n["box"][3] - n["box"][1]
        if w >= 120 and h >= 120:
            hits.append(t)
    return hits


def empty_state(nodes):
    return [n["text"] for n in nodes if re.search(
        r"nothing planned|is empty|no dishes match|your own recipes live here|nothing to buy", n["text"] or "", re.I)]


def loading_state(nodes):
    return [n["text"] for n in nodes if re.search(r"\bloading\b|please wait", n["text"] or "", re.I)]


def modal_open(nodes=None):
    nodes = nodes if nodes is not None else dump()
    return [n["text"] for n in nodes if re.search(r"^Plan this dish$|^Pick a dish for", n["text"] or "")]


def close_sheets():
    """A sheet left open covers every later scene, so close it before anything else and prove
    it is gone rather than assuming the tap landed."""
    for _ in range(3):
        if not modal_open():
            return True
        close = find(r"^Close$", retries=1)
        if close:
            tap(close)
        else:
            back()
        time.sleep(1.5)
    return not modal_open()


def debug_shot(tag):
    """Keep a picture of a screen that blocked the run, so the cause is visible, not inferred."""
    d = Path(state["dir"])
    path = d / f"debug-{tag}.png"
    with open(path, "wb") as fh:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=fh, timeout=60)
    (d / f"debug-{tag}.xml").write_text(adb("shell", "cat", "/sdcard/w.xml").stdout)
    state["diag"].append(f"debug shot {path.name}")
    return path.name


def capture(scene, note=""):
    state["n"] += 1
    idx = state["n"]
    d = Path(state["dir"])
    require_app(f"capture {scene}")
    name = f"{state['theme']}-{scene}.png"
    with open(d / name, "wb") as fh:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=fh, timeout=60)
    xml = adb("shell", "cat", "/sdcard/w.xml").stdout
    (d / f"{idx:02d}-{state['theme']}-{scene}.xml").write_text(xml)
    nodes = dump()
    entry = {"scene": scene, "theme": state["theme"], "file": name, "nodes": len(nodes),
             "placeholder": big_placeholder(nodes), "empty": empty_state(nodes),
             "loading": loading_state(nodes), "modal": modal_open(nodes), "note": note}
    state["shots"].append(entry)
    state["log"].append(f"{idx:02d} {state['theme']} {scene}")
    print(json.dumps(entry))
    return entry


def on_home(nodes=None):
    nodes = nodes if nodes is not None else dump()
    return (any(re.search(r",\s*Home$", n["desc"] or "") for n in nodes)
            and any(re.search(r"Good (morning|afternoon|evening)", n["text"] or "") for n in nodes))


def type_into(node, value):
    tap(node)
    adb("shell", "input", "text", value.replace(" ", "%s"))
    time.sleep(0.7)
    back()
    time.sleep(0.4)


def onboard():
    """First run is four steps: name and place, diet and consent, household, get started.
    Drive it by the labels the screen actually shows, and prove Home exists afterwards."""
    for _ in range(3):
        if on_home():
            return True
        for _ in range(12):
            nodes = dump()
            if on_home(nodes):
                return True
            consent = next((n for n in nodes if "I consent to CraveCast" in (n["text"] or "")), None)
            if consent and not state["consent"]:
                tap(consent)
                state["consent"] = True
                time.sleep(0.8)
                continue
            fields = [n for n in nodes if "EditText" in n["cls"] and not (n["text"] or "").strip()]
            if fields and not state["filled0"] and find(r"What should we call you", nodes=nodes, retries=1):
                for node, value in zip(fields[:3], ("Anna", "Uttar Pradesh", "Lucknow")):
                    type_into(node, value)
                state["filled0"] = True
                continue
            start = find(r"Get started", nodes=nodes, retries=1)
            if start:
                tap(start)
                time.sleep(6)
                dismiss_system_dialog()
                continue
            nxt = find(r"^Next", nodes=nodes, retries=1)
            if nxt:
                tap(nxt)
                time.sleep(2.5)
                continue
            state["diag"].append("onboard: no control found, screen text=" +
                                 "; ".join((n["text"] or "")[:30] for n in nodes if (n["text"] or "").strip())[:400])
            scroll_down(400)
        time.sleep(2)
    return on_home()


def add_kitchen_items(names):
    """The Kitchen screen's own add form: a real user path, and the one control whose labels
    are fixed, so it cannot silently do nothing."""
    added = []
    if not tab("Kitchen"):
        return added
    for name in names:
        n = find(r"^\+ Add item$", retries=2)
        if not n:
            break
        tap(n)
        time.sleep(1.2)
        field = find(r"Ingredient \(e\.g\.", retries=2)
        if not field:
            break
        tap(field)
        adb("shell", "input", "text", name.replace(" ", "%s"))
        time.sleep(0.8)
        back()
        time.sleep(0.5)
        save = find(r"^Save$", retries=2)
        if not save:
            break
        tap(save)
        time.sleep(2.5)
        added.append(name)
    count = find(r"^\d+ items?$", retries=2)
    return {"added": added, "count": count["text"] if count else "unknown"}


def plan_meals(slots=("breakfast", "lunch", "dinner", "snacks")):
    """+ Add <slot> opens the dish picker; picking a dish opens the plan sheet, which still needs
    its Plan button pressed, and the sheet only counts as saved once it is gone."""
    planned = []
    if not tab("Calendar"):
        return planned
    for slot in slots:
        close_sheets()
        n = None
        for _ in range(4):
            n = find(r"^\+ Add " + slot + r"$", retries=1)
            if n:
                break
            scroll_down(400)
        if not n:
            state["diag"].append(f"plan {slot}: no add control")
            continue
        tap(n)
        time.sleep(2.5)
        rows = [x for x in dump() if (x["desc"] or "").strip() and len(x["desc"]) > 5
                and 900 < x["cy"] < 1600 and not x["desc"].startswith(",")
                and not re.search(r"close|cancel|search", x["desc"], re.I)]
        if not modal_open() or not rows:
            state["diag"].append(f"plan {slot}: picker open={bool(modal_open())} rows={len(rows)}")
            close_sheets()
            continue
        pick = rows[0]["desc"]
        tap(rows[0])
        time.sleep(3.5)
        # The sheet opens on Dinner whatever slot was asked for, so the meal has to be set
        # explicitly or every plan lands in the same slot.
        meal_chip = find(r"^" + slot + r"$", retries=2)
        if meal_chip:
            tap(meal_chip)
            time.sleep(1.0)
        else:
            state["diag"].append(f"plan {slot}: no meal chip in the sheet")
        for attempt in range(3):
            nodes = dump()
            plan_btn = next((n for n in nodes if (n["desc"] or "") == "Plan"), None)
            if attempt == 0 or (plan_btn and not (plan_btn["box"][3] > plan_btn["box"][1] > 0
                                                  and plan_btn["box"][1] < 1750)):
                adb("shell", "input", "swipe", "540", "1450", "540", "980", "300")
                time.sleep(1.2)
                nodes = dump()
                state["diag"].append(f"plan {slot}: scrolled the sheet to reach Plan")
            alert = [n["text"] for n in nodes if re.search(r"could not plan|nothing was saved", n["text"] or "", re.I)]
            if alert:
                state["diag"].append(f"plan {slot}: alert={alert}")
                ok = find(r"^OK$", nodes=nodes, retries=1)
                if ok:
                    tap(ok)
                break
            save = next((n for n in nodes if (n["desc"] or "") == "Plan" and n["cy"] > 1300), None) or \
                   find(r"^Plan$", nodes=nodes, retries=1)
            if not save:
                state["diag"].append(f"plan {slot}: no Plan button, screen=" +
                                     "; ".join((n["text"] or "")[:24] for n in nodes if (n["text"] or "").strip())[:300])
                break
            tap(save)
            time.sleep(3.0)
            if not modal_open():
                break
            state["diag"].append(f"plan {slot}: sheet still open after Plan attempt {attempt + 1}")
            if attempt == 2:
                debug_shot(f"plan-{slot}")
        if modal_open():
            close_sheets()
        else:
            planned.append(f"{slot}:{pick}")
        time.sleep(1.0)
    return planned


def clear_cuisine():
    """Only the empty state's own clear control; the cuisine chip opens a picker, so tapping it
    blind would leave a different filter on."""
    n = find(r"^Clear all filters$", retries=1)
    if n:
        tap(n)
        time.sleep(1.8)
        return "Clear all filters"
    return None


def pick_cuisine():
    """Tap cuisine chips one at a time and keep the first whose visible cards all carry a photo.
    Tapping a selected chip clears it, so a rejected cuisine is switched back off before the next."""
    adb("shell", "input", "swipe", "150", "430", "950", "430", "300")
    time.sleep(1.0)
    tried = []
    for _ in range(4):
        chips = [n for n in dump() if re.search(r"\(\d+\)$", (n["desc"] or n["text"] or ""))
                 and 300 < n["cy"] < 700 and (n["desc"] or n["text"]) not in tried]
        if not chips:
            adb("shell", "input", "swipe", "950", "430", "150", "430", "300")
            time.sleep(1.0)
            continue
        for chip in chips[:3]:
            name = chip["desc"] or chip["text"]
            tried.append(name)
            tap(chip)
            cards, bad = [], []
            for _ in range(4):
                time.sleep(2.0)
                nodes = dump()
                bad = big_placeholder(nodes)
                # Dish cards are counted by their meta line ("40 min · Punjab"): the card's own
                # resource id is not always present in a dump, and an empty grid has none.
                cards = [n for n in nodes if re.search(r"\d+\s*min\s*·", n["text"] or "")]
                if len(cards) >= 2 or bad:
                    break
            state["diag"].append(f"cuisine {name}: cards={len(cards)} placeholders={len(bad)} {bad[:2]}")
            if len(cards) >= 1 and not bad:
                return name
            again = next((n for n in dump() if (n["desc"] or n["text"] or "") == name), None)
            if again:
                tap(again)
                time.sleep(1.5)
    state["diag"].append(f"no clean cuisine among {tried}")
    return None


def open_hero_recipe():
    """The hero card is the biggest bento card on Home; open it by tapping the card itself."""
    if not tab("Home"):
        return None
    time.sleep(2.0)
    cards = [n for n in dump() if (n["rid"] or "").startswith("bento-")]
    if not cards:
        return None
    hero = max(cards, key=lambda n: (n["box"][2] - n["box"][0]) * (n["box"][3] - n["box"][1]))
    tap(hero)
    time.sleep(3.0)
    if find(r"^Ingredients$", retries=3) or find(r"^ing-\d+$", retries=1):
        return hero["desc"] or hero["text"]
    state["diag"].append("hero tap did not open a recipe")
    return None


def scene_home():
    close_sheets()
    tab("Home")
    time.sleep(2.5)
    return capture("1-home")


def clear_search_text():
    """Only touch the field when it holds a query: tapping an empty field focuses it and leaves a
    caret in the frame, and the Explore header is fixed so it cannot be scrolled away."""
    field = next((n for n in dump() if "EditText" in n["cls"]), None)
    if not field:
        return False
    text = (field["text"] or "").strip()
    if text and not re.search(r"Search dishes", text, re.I):
        tap(field)
        adb("shell", "input", "keyevent", "123")
        adb("shell", "input", "keyevent", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67")
        time.sleep(1.0)
        back()
        time.sleep(0.8)
    for _ in range(3):
        nodes = dump()
        f = next((n for n in nodes if "EditText" in n["cls"]), None)
        if not f or not f.get("focused"):
            return True
        adb("shell", "input", "keyevent", "111")
        time.sleep(0.6)
        back()
        time.sleep(0.8)
    return True


def chip_row_to_start(times=4):
    for _ in range(times):
        adb("shell", "input", "swipe", "250", "430", "950", "430", "300")
        time.sleep(0.7)


def chip_into_view(name, tries=6):
    for _ in range(tries):
        chip = next((n for n in dump() if (n["desc"] or n["text"] or "").startswith(name)), None)
        if not chip:
            return False
        x1, y1, x2, y2 = chip["box"]
        if x1 >= 42 and x2 <= 1038 and (x2 - x1) > 40:
            return True
        if x1 >= 900:
            adb("shell", "input", "swipe", "900", "430", "250", "430", "300")
        else:
            adb("shell", "input", "swipe", "250", "430", "900", "430", "300")
        time.sleep(0.8)
    return False


def scene_explore():
    """Frame the cuisine chips whole, starting from the first one, with the photographed grid
    under them. Scrolled down a little so the search field (and any caret in it) is out of frame."""
    close_sheets()
    if not tab("Explore"):
        return capture("2-explore", "Explore tab not found")
    time.sleep(1.5)
    clear_search_text()
    clear_cuisine()
    chip_row_to_start()
    time.sleep(1.0)
    nodes = dump()
    field = next((n for n in nodes if "EditText" in n["cls"]), None)
    chips = [(c["desc"] or c["text"]) for c in nodes
             if re.search(r"\(\d+\)$", (c["desc"] or c["text"] or "")) and 300 < c["cy"] < 700]
    return capture("2-explore", f"caret={'yes' if field and field.get('focused') else 'no'}; "
                                f"first chips: {', '.join(chips[:3])}")


def scene_recipe():
    close_sheets()
    name = open_hero_recipe()
    time.sleep(1.0)
    return capture("3-recipe", f"recipe: {name or 'none opened'}")


def scene_kitchen():
    close_sheets()
    if not tab("Kitchen"):
        return capture("5-kitchen", "Kitchen tab not found")
    time.sleep(2.0)
    count = find(r"^\d+ items?$", retries=1)
    return capture("5-kitchen", f"inventory: {count['text'] if count else 'unknown'}")


def scene_planner():
    close_sheets()
    if not tab("Calendar"):
        return capture("4-planner", "Calendar tab not found")
    time.sleep(2.0)
    # Every slot is planned before the capture, so the top of the day is the frame: the week
    # strip, the selected day and Breakfast with its meal. Scrolling cuts a card in half.
    tab("Calendar")
    time.sleep(1.5)
    scroll_to_top(3)
    return capture("4-planner")


def scene_search():
    close_sheets()
    if not tab("Explore"):
        return capture("6-search", "Explore tab not found")
    time.sleep(1.5)
    f = find(r"Search dishes", retries=2) or next((n for n in dump() if "EditText" in n["cls"]), None)
    if not f:
        return capture("6-search", "no search field")
    tap(f)
    adb("shell", "input", "text", "paneer")
    time.sleep(3.5)
    back()
    time.sleep(2.0)
    nodes = dump()
    clear = find(r"^Clear all filters$", nodes=nodes, retries=1)
    if clear:
        tap(clear)
        time.sleep(3.5)
        nodes = dump()
        if empty_state(nodes):
            f = find(r"Search dishes", nodes=nodes, retries=1)
            if f:
                tap(f)
                adb("shell", "input", "text", "paneer")
                time.sleep(3.5)
                back()
                time.sleep(2.0)
    return capture("6-search", "search: paneer")


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "results/store")
    out.mkdir(parents=True, exist_ok=True)
    state["dir"] = str(out)
    adb("shell", "am", "start", "-n", MAIN)
    time.sleep(6)
    dismiss_system_dialog()
    require_app("start")
    if not onboard():
        (out / "diag.txt").write_text("\n".join(state["diag"]) + "\n")
        (out / "logcat.txt").write_text(adb("shell", "logcat", "-d", "-t", "400", timeout=120).stdout)
        raise SystemExit("onboarding did not reach Home")
    state["theme"] = "light"
    adb("shell", "cmd", "uimode", "night", "no")
    time.sleep(3)

    kitchen = add_kitchen_items(["basmati rice", "paneer", "onions", "tomatoes", "ghee"])
    planned = plan_meals()
    prepared = {"kitchen": kitchen, "planned": planned}
    print(json.dumps({"prepared": prepared}))
    state["diag"].append(f"prepared: {prepared}")

    only = sys.argv[2] if len(sys.argv) > 2 else ""
    for theme in ("light", "dark"):
        state["theme"] = theme
        adb("shell", "cmd", "uimode", "night", "yes" if theme == "dark" else "no")
        time.sleep(3.5)
        if only == "explore":
            scene_explore()
            continue
        scene_home()
        scene_explore()
        scene_recipe()
        scene_kitchen()
        scene_planner()
        scene_search()

    (out / "shots.json").write_text(json.dumps(state["shots"], indent=2))
    (out / "steps.txt").write_text("\n".join(state["log"]) + "\n")
    (out / "diag.txt").write_text("\n".join(state["diag"]) + "\n")
    bad = [f"{s['theme']}-{s['scene']}" for s in state["shots"]
           if s["placeholder"] or s["loading"] or s["empty"] or s.get("modal") or s["nodes"] < 5]
    print("shots:", len(state["shots"]), "flagged:", bad)
    if bad:
        raise SystemExit("flagged frames: " + ", ".join(bad))
    return 0


if __name__ == "__main__":
    sys.exit(main())
