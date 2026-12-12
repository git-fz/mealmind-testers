#!/usr/bin/env python3
"""Store screenshot set: six scenes, light theme then dark, at the emulator's native
resolution (1080x1920, 9:16 portrait). No model, fixed taps.

Usage: python3 scripts/android/storeshots.py <results dir>

Writes <dir>/light-1-home.png ... <dir>/dark-6-search.png plus a matching .xml per shot and
<dir>/shots.json with, per shot: scene, theme, file, px, placeholder, loading, empty and note.

Real state is built first (a photographed hero, ingredients ticked into Kitchen from a real
recipe, three planned meals) so no scene can land on an empty or placeholder state. Every
scene records what it actually found, so a bad frame is visible in the JSON, not just on screen.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

APP = "com.cravecast.app"
PHOTO_CUISINES = ("Awadhi", "Mughlai", "Punjabi", "Bengali", "Hyderabadi", "Kashmiri", "Bihari")
state = {"n": 0, "dir": "", "theme": "light", "log": [], "shots": []}


def adb(*a, timeout=90):
    return subprocess.run(["adb", *a], capture_output=True, text=True, timeout=timeout)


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
        nodes.append({"text": attr("text"), "desc": attr("content-desc"), "rid": attr("resource-id"),
                      "cls": attr("class"), "clickable": attr("clickable") == "true",
                      "focused": attr("focused") == "true",
                      "cx": (x1 + x2) // 2, "cy": (y1 + y2) // 2, "box": (x1, y1, x2, y2)})
    return nodes


def find(pattern, nodes=None, retries=3):
    """Labels sit on child Text nodes that are not themselves clickable, so match anything
    and tap its centre: the touch lands on the parent control."""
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


def swipe_up():
    adb("shell", "input", "swipe", "540", "1400", "540", "700", "300")
    time.sleep(0.8)


def swipe_down():
    adb("shell", "input", "swipe", "540", "700", "540", "1500", "300")
    time.sleep(0.8)


def tab(name):
    n = find(r"(^|,\s*)" + name + r"($|,|\s)")
    if not n:
        return False
    tap(n)
    time.sleep(1.2)
    return True


def clear_overlays():
    for _ in range(2):
        n = find(r"^(cancel)$", retries=1)
        if not n:
            break
        tap(n)
    for _ in range(3):
        if any("EditText" in x["cls"] and x.get("focused") for x in dump()):
            back()
        else:
            break


def reset_home():
    clear_overlays()
    for _ in range(4):
        if find(r"(^|,\s*)Home($|,)", retries=1):
            break
        back()
        clear_overlays()
    tab("Home")
    for _ in range(3):
        swipe_down()


def emoji_texts(nodes):
    return [t for t in ((n["text"] or "").strip() for n in nodes)
            if t and len(t) <= 4 and any(ord(ch) > 0x1F000 for ch in t)]


def empty_state(nodes):
    return any(re.search(r"nothing planned|is empty|no dishes match|your own recipes live here|add your first",
                         n["text"] or "", re.I) for n in nodes)


def loading_state(nodes):
    return any(re.search(r"loading|please wait", n["text"] or "", re.I) for n in nodes)


def capture(scene, note=""):
    state["n"] += 1
    idx = state["n"]
    d = Path(state["dir"])
    name = f"{state['theme']}-{scene}.png"
    with open(d / name, "wb") as fh:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=fh, timeout=60)
    xml = adb("shell", "cat", "/sdcard/w.xml").stdout
    (d / f"{idx:02d}-{state['theme']}-{scene}.xml").write_text(xml)
    nodes = dump()
    entry = {"scene": scene, "theme": state["theme"], "file": name,
             "placeholder": bool(emoji_texts(nodes)), "loading": loading_state(nodes),
             "empty": empty_state(nodes), "note": note}
    state["shots"].append(entry)
    state["log"].append(f"{idx:02d} {state['theme']} {scene}")
    print(json.dumps(entry))
    return entry


def hero_has_photo():
    return any("ImageView" in n["cls"] and (n["box"][3] - n["box"][1]) > 300 for n in dump())


def hero_with_photo():
    for _ in range(5):
        if hero_has_photo():
            return True
        n = find(r"Show me something else")
        if not n:
            return False
        tap(n)
        time.sleep(2.2)
    return hero_has_photo()


def onboard():
    if not find(r"Step 1 of 4", retries=1):
        return "already onboarded"
    nodes = dump()
    country = next((n for n in nodes if n["text"] == "India"), None)
    if country:
        tap(country)
    fields = [n for n in dump() if "EditText" in n["cls"]]
    for idx, value in ((0, "Anna"), (1, "Uttar Pradesh")):
        if idx < len(fields):
            tap(fields[idx])
            adb("shell", "input", "text", value)
            time.sleep(0.6)
    for label in (r"^(next|continue)", r"^(non-?vegetarian|vegetarian|vegan|eggetarian)$", r"^(next|continue)"):
        n = find(label)
        if n:
            tap(n)
        time.sleep(0.8)
    chips = [n for n in dump() if n["text"] and not re.search(r"next|continue|back|skip|step", n["text"], re.I)
             and n["cy"] > 900]
    if chips:
        tap(chips[0])
    n = find(r"^(next|continue)")
    if n:
        tap(n)
    n = find(r"start|let'?s|done|all set|finish|next|continue")
    if n:
        tap(n)
    time.sleep(5)
    return "onboarded"


def open_hero_recipe():
    """The hero card has a photo and real ingredients, so it is the reliable recipe to open."""
    reset_home()
    if not hero_with_photo():
        return None
    nodes = dump()
    titles = [n for n in nodes if (n["text"] or "").strip() and len(n["text"]) > 6
              and 600 < n["cy"] < 1100 and not re.search(r"^(Show me|Lunch|Dinner|Breakfast|Main:)", n["text"])]
    for t in titles[:2]:
        tap(t)
        time.sleep(2.5)
        if find(r"^ing-\d+$", retries=1) or find(r"Ingredients", retries=1):
            return t["text"]
        back()
        time.sleep(1.0)
    return None


def tick_ingredients(count=5):
    ticked = 0
    for _ in range(6):
        rows = [x for x in dump() if re.match(r"^ing-\d+$", x["rid"])]
        for r in rows:
            if ticked >= count:
                break
            tap(r)
            ticked += 1
            time.sleep(0.5)
        if ticked >= count:
            break
        swipe_up()
    clear_overlays()
    return ticked


def prepare_planner():
    if not tab("Calendar"):
        return 0
    planned = 0
    for slot in ("breakfast", "lunch", "dinner"):
        n = None
        for _ in range(5):
            n = find(r"\+ Add " + slot)
            if n:
                break
            adb("shell", "input", "swipe", "540", "1500", "540", "800", "300")
            time.sleep(0.8)
        if not n:
            continue
        tap(n)
        time.sleep(2.5)
        rows = [x for x in dump() if (x["desc"] or "").strip() and len(x["desc"]) > 5]
        if not rows:
            back()
            continue
        tap(rows[0])
        time.sleep(2.5)
        planned += 1
    tab("Home")
    return planned


def choose_cuisine_chip():
    """Scroll the cuisine chip row looking for a cuisine whose dishes are photographed."""
    for _ in range(8):
        nodes = dump()
        chips = [n for n in nodes if (n["text"] or "").strip() and re.search(r"\(\d+\)$", n["text"])
                 and n["cy"] < 620]
        for n in chips:
            if any(n["text"].startswith(c) for c in PHOTO_CUISINES):
                return n
        adb("shell", "input", "swipe", "900", "300", "200", "300", "400")
        time.sleep(0.9)
    nodes = dump()
    chips = [n for n in nodes if (n["text"] or "").strip() and re.search(r"\(\d+\)$", n["text"]) and n["cy"] < 620]
    return chips[0] if chips else None


def clear_cuisine():
    n = find(r"^Browse by cuisine$")
    if n:
        tap(n)
        time.sleep(1.5)


def scene_home():
    reset_home()
    ok = hero_with_photo()
    time.sleep(1.5)
    return capture("1-home", "hero photo" if ok else "hero has no photo")


def scene_explore():
    reset_home()
    if not tab("Explore"):
        return capture("2-explore", "Explore tab not found")
    time.sleep(1.5)
    chip = choose_cuisine_chip()
    if chip:
        tap(chip)
        time.sleep(2.5)
    swipe_down()
    time.sleep(1.5)
    return capture("2-explore", f"cuisine filter: {chip['text'] if chip else 'none'}")


def scene_recipe():
    name = open_hero_recipe()
    time.sleep(2.0)
    for _ in range(2):
        swipe_down()
    time.sleep(1.0)
    return capture("3-recipe", f"recipe: {name or 'none opened'}")


def scene_kitchen():
    reset_home()
    if not tab("Kitchen"):
        return capture("5-kitchen", "Kitchen tab not found")
    time.sleep(2.0)
    items = find(r"\d+ items?", retries=1)
    return capture("5-kitchen", f"kitchen list ({items['text'] if items else 'count unknown'})")


def scene_planner():
    reset_home()
    if not tab("Calendar"):
        return capture("4-planner", "Calendar tab not found")
    time.sleep(2.0)
    n = find(r"^Week view$", retries=1)
    if n:
        tap(n)
        time.sleep(2.0)
    return capture("4-planner", "planner")


def scene_search():
    reset_home()
    if not tab("Explore"):
        return capture("6-search", "Explore tab not found")
    clear_cuisine()
    f = find(r"Search dishes") or next((n for n in dump() if "EditText" in n["cls"]), None)
    if not f:
        return capture("6-search", "no search field")
    tap(f)
    adb("shell", "input", "text", "paneer")
    time.sleep(3.5)
    back()
    time.sleep(2.0)
    nodes = dump()
    for _ in range(3):
        if any(len(n["text"] or "") > 6 for n in nodes):
            break
        time.sleep(1.5)
        nodes = dump()
    return capture("6-search", "search: paneer")


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "results/store")
    out.mkdir(parents=True, exist_ok=True)
    state["dir"] = str(out)
    adb("shell", "am", "start", "-n", f"{APP}/.MainActivity")
    time.sleep(6)
    onboard()
    state["theme"] = "light"
    adb("shell", "cmd", "uimode", "night", "no")
    time.sleep(3)
    hero_with_photo()
    recipe = open_hero_recipe()
    ticked = tick_ingredients(5)
    planned = prepare_planner()
    print(json.dumps({"prepared": {"recipe": recipe, "ticked": ticked, "planned": planned}}))
    for theme in ("light", "dark"):
        state["theme"] = theme
        adb("shell", "cmd", "uimode", "night", "yes" if theme == "dark" else "no")
        time.sleep(3)
        scene_home()
        scene_explore()
        scene_recipe()
        scene_kitchen()
        scene_planner()
        scene_search()
    (out / "shots.json").write_text(json.dumps(state["shots"], indent=2))
    (out / "steps.txt").write_text("\n".join(state["log"]) + "\n")
    bad = [f"{s['theme']}-{s['scene']}" for s in state["shots"] if s["placeholder"] or s["loading"] or s["empty"]]
    print("shots:", len(state["shots"]), "flagged:", bad)
    return 0


if __name__ == "__main__":
    sys.exit(main())
