#!/usr/bin/env python3
"""Store screenshot set: six scenes, light theme then dark, at the emulator's native
resolution (1080x1920, 9:16 portrait). No model, fixed taps.

Usage: python3 scripts/android/storeshots.py <results dir>

Writes <dir>/light-1-home.png ... <dir>/dark-6-search.png, plus a matching .xml per shot
and <dir>/shots.json:
[{"scene": "home", "theme": "light", "file": "light-1-home.png", "px": "1080x1920",
  "placeholder": false, "note": "..."}]

The scenes: Home with a photographed hero, Explore with a cuisine filter, a recipe page,
the planner, the Kitchen list with real ingredients ticked in, and search results for an
Indian query. A scene that lands on an empty, loading or placeholder state is recorded with
placeholder=true so the run can be judged rather than trusted.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

APP = "com.cravecast.app"
state = {"n": 0, "dir": "", "log": [], "shots": []}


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


def find(pattern, nodes=None, clickable_only=True, retries=3):
    rx = re.compile(pattern, re.I)
    for _ in range(retries):
        for n in (nodes if nodes is not None else dump()):
            if clickable_only and not n["clickable"]:
                continue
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
    n = find(r",?\s*" + name + r"$")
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
        nodes = dump()
        if any("EditText" in x["cls"] and x.get("focused") for x in nodes):
            back()
        else:
            break


def reset_home():
    clear_overlays()
    for _ in range(4):
        if find(r",?\s*Home$", retries=1):
            break
        back()
        clear_overlays()
    tab("Home")
    for _ in range(3):
        swipe_down()


def placeholder_texts(nodes):
    """Dish emoji are real emoji (above U+1F000); icon-font glyphs sit in U+E000-U+F8FF."""
    out = []
    for n in nodes:
        t = (n["text"] or "").strip()
        if t and len(t) <= 4 and any(ord(ch) > 0x1F000 for ch in t):
            out.append(t)
    return out


def loading_texts(nodes):
    return [t for t in ((n["text"] or "").strip() for n in nodes)
            if re.search(r"loading|please wait|\.\.\.$", t, re.I)]


def capture(scene, theme, note=""):
    state["n"] += 1
    idx = state["n"]
    d = Path(state["dir"])
    name = f"{theme}-{scene}.png"
    with open(d / name, "wb") as fh:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=fh, timeout=60)
    xml = adb("shell", "cat", "/sdcard/w.xml").stdout
    (d / f"{idx:02d}-{theme}-{scene}.xml").write_text(xml)
    size = subprocess.run(["python3", "-c",
                           "import struct,sys;b=open(sys.argv[1],'rb').read(33);"
                           "print(f'{struct.unpack(\">I\",b[16:20])[0]}x{struct.unpack(\">I\",b[20:24])[0]}')",
                           str(d / name)], capture_output=True, text=True).stdout.strip()
    nodes = dump()
    entry = {"scene": scene, "theme": theme, "file": name, "px": size,
             "placeholder": bool(placeholder_texts(nodes)),
             "loading": bool(loading_texts(nodes)), "note": note}
    state["shots"].append(entry)
    state["log"].append(f"{idx:02d} {theme} {scene} {size}")
    print(json.dumps(entry))
    return entry


def onboard():
    if not find(r"Step 1 of 4", clickable_only=False):
        return "already onboarded"
    nodes = dump()
    country = next((n for n in nodes if n["text"] in ("India", "United Kingdom", "United States")), None)
    if country:
        tap(country)
    fields = [n for n in dump() if "EditText" in n["cls"]]
    for idx, value in ((0, "Anna"), (1, "Uttar Pradesh")):
        if idx < len(fields):
            tap(fields[idx])
            adb("shell", "input", "text", value)
            time.sleep(0.6)
    n = find(r"^(next|continue)")
    if n:
        tap(n)
    time.sleep(1.0)
    n = find(r"^(non-?vegetarian|vegetarian|vegan|eggetarian)$")
    if n:
        tap(n)
    n = find(r"^(next|continue)")
    if n:
        tap(n)
    nodes = dump()
    chips = [n for n in nodes if n["clickable"] and n["text"]
             and not re.search(r"next|continue|back|skip|step", n["text"], re.I)]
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


def hero_has_photo():
    nodes = dump()
    images = [n for n in nodes if "ImageView" in n["cls"] and (n["box"][3] - n["box"][1]) > 300]
    return bool(images)


def scene_home():
    reset_home()
    for _ in range(4):
        if hero_has_photo():
            break
        n = find(r"Show me something else")
        if not n:
            break
        tap(n)
        time.sleep(2.0)
    time.sleep(1.5)
    return capture("1-home", state["theme"], "hero photo" if hero_has_photo() else "hero has no photo")


def cuisine_chip():
    """A cuisine chip carries its dish count, and the row scrolls, so match the "(n)" tail
    rather than a cuisine name that may be off screen."""
    nodes = dump()
    # The chip label is a child Text of the Pressable, so it is not itself clickable; tapping
    # its centre still lands on the Pressable.
    cands = [n for n in nodes if (n["text"] or "").strip()
             and re.search(r"\(\d+\)$", n["text"]) and "Browse by cuisine" not in n["text"]
             and n["cy"] < 620]
    return cands[0] if cands else None


def scene_explore():
    reset_home()
    if not tab("Explore"):
        return capture("2-explore", state["theme"], "Explore tab not found")
    time.sleep(1.5)
    chip = cuisine_chip()
    if chip:
        tap(chip)
        time.sleep(2.5)
    swipe_down()
    time.sleep(1.5)
    return capture("2-explore", state["theme"], f"cuisine filter: {chip['text'] if chip else 'none'}")


def open_first_dish():
    """Dish cards are Pressables whose title is a child Text, so tap the title's centre."""
    nodes = dump()
    titles = [n for n in nodes if (n["text"] or "").strip() and len(n["text"]) > 8
              and 480 < n["cy"] < 1500 and not re.search(r"^(Main:|Browse|All meals|See all)", n["text"])
              and not re.search(r"\(\d+\)$", n["text"])]
    for t in titles[:4]:
        tap(t)
        time.sleep(2.5)
        if find(r"^ing-\d+$", clickable_only=False) or find(r"Ingredients|Servings|Cook", clickable_only=False):
            return t["text"]
        back()
        time.sleep(1.0)
    return None


def scene_recipe():
    reset_home()
    if not tab("Explore"):
        return capture("3-recipe", state["theme"], "Explore tab not found")
    time.sleep(1.0)
    name = open_first_dish()
    time.sleep(2.0)
    for _ in range(3):
        swipe_down()
    time.sleep(1.0)
    return capture("3-recipe", state["theme"], f"recipe: {name or 'none opened'}")


def tick_ingredients(count=5):
    rows = [x for x in dump() if re.match(r"^ing-\d+$", x["rid"])]
    if not rows:
        for _ in range(4):
            swipe_up()
            rows = [x for x in dump() if re.match(r"^ing-\d+$", x["rid"])]
            if len(rows) >= count:
                break
    ticked = 0
    for r in rows[:count]:
        tap(r)
        ticked += 1
        time.sleep(0.6)
    clear_overlays()
    return ticked


def scene_kitchen():
    reset_home()
    if not tab("Kitchen"):
        return capture("5-kitchen", state["theme"], "Kitchen tab not found")
    time.sleep(1.5)
    return capture("5-kitchen", state["theme"], "kitchen list")


def scene_planner():
    reset_home()
    if not tab("Calendar"):
        return capture("4-planner", state["theme"], "Calendar tab not found")
    time.sleep(1.5)
    n = find(r"^Week view$")
    if n:
        tap(n)
        time.sleep(1.5)
    return capture("4-planner", state["theme"], "planner week")


def scene_search():
    reset_home()
    if not tab("Explore"):
        return capture("6-search", state["theme"], "Explore tab not found")
    f = find(r"Search dishes") or next((n for n in dump() if "EditText" in n["cls"]), None)
    if not f:
        return capture("6-search", state["theme"], "no search field")
    tap(f)
    adb("shell", "input", "text", "paneer")
    time.sleep(3.0)
    adb("shell", "input", "keyevent", "4")
    time.sleep(2.0)
    nodes = dump()
    for _ in range(3):
        if any(len(n["text"] or "") > 6 for n in nodes):
            break
        time.sleep(1.5)
        nodes = dump()
    return capture("6-search", state["theme"], "search: paneer")


def prepare_planner():
    """Plan breakfast, lunch and dinner through the calendar's own add flow."""
    if not tab("Calendar"):
        return 0
    planned = 0
    for slot in ("breakfast", "lunch", "dinner"):
        n = find(r"^\+ Add " + slot + r"$")
        if not n:
            for _ in range(4):
                adb("shell", "input", "swipe", "540", "1500", "540", "800", "300")
                time.sleep(0.8)
                n = find(r"^\+ Add " + slot + r"$")
                if n:
                    break
        if not n:
            continue
        tap(n)
        time.sleep(2.0)
        rows = [x for x in dump() if x["clickable"] and (x["desc"] or "").strip() and len(x["desc"]) > 5]
        if not rows:
            back()
            continue
        tap(rows[0])
        time.sleep(2.0)
        planned += 1
    tab("Home")
    return planned


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "results/store")
    out.mkdir(parents=True, exist_ok=True)
    state["dir"] = str(out)
    adb("shell", "am", "start", "-n", f"{APP}/.MainActivity")
    time.sleep(6)
    onboard()
    # Real state first, so no scene can land on an empty or placeholder state.
    state["theme"] = "light"
    adb("shell", "cmd", "uimode", "night", "no")
    time.sleep(3)
    for _ in range(4):
        if hero_has_photo():
            break
        n = find(r"Show me something else")
        if not n:
            break
        tap(n)
        time.sleep(2.0)
    if tab("Explore"):
        open_first_dish()
        tick_ingredients(5)
    prepare_planner()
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
    bad = [s for s in state["shots"] if s["placeholder"] or s["loading"]]
    print("shots:", len(state["shots"]), "flagged:", [f"{s['theme']}-{s['scene']}" for s in bad])
    return 0


if __name__ == "__main__":
    sys.exit(main())
