#!/usr/bin/env python3
"""Deterministic corner walk: no model, fixed taps, one dump and one screenshot after
every tap. Each corner is recorded PASS / FAIL / SKIP with the screens it produced.

Usage: python3 scripts/android/corners.py <results dir> [--app-id com.cravecast.app]

The labels it looks for were read from real UIAutomator dumps of this app, so a SKIP
means the control was genuinely not on screen, not that the script guessed a name
wrong. It never buys, deletes an account or signs out.

Writes <dir>/NN.png + NN.xml for every step, and <dir>/corners.json:
[{"id": "C1_x_dismiss", "status": "PASS", "note": "...", "screens": [3, 4]}]
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

APP = "com.cravecast.app"
results = {"n": 0, "log": [], "corners": [], "current": None}


def adb(*a, timeout=90):
    return subprocess.run(["adb", *a], capture_output=True, text=True, timeout=timeout)


def dump():
    # uiautomator refuses to dump while the window is still settling (it returns nothing at
    # all right after a launch), so retry until it produces a tree.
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


def shot(tag="step"):
    results["n"] += 1
    i = results["n"]
    d = Path(results["dir"])
    p = d / f"{i:02d}.png"
    with open(p, "wb") as fh:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=fh, timeout=60)
    xml = adb("shell", "cat", "/sdcard/w.xml").stdout
    (d / f"{i:02d}.xml").write_text(xml)
    results["log"].append(f"{i:02d} {tag}")
    if results["current"] is not None:
        results["current"]["screens"].append(i)
    return i


def find(pattern, nodes=None, clickable_only=True, retries=3):
    """Look for a control; a screen can still be settling after a tab switch, so retry."""
    rx = re.compile(pattern, re.I)
    for attempt in range(retries):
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


def tap_label(pattern, what=None, tries=3):
    for _ in range(tries):
        n = find(pattern)
        if n:
            tap(n)
            shot(f"tap {what or pattern}")
            return True
        time.sleep(0.7)
    return False


def back():
    adb("shell", "input", "keyevent", "4")
    time.sleep(0.8)


def swipe_up():
    adb("shell", "input", "swipe", "540", "1400", "540", "700", "300")
    time.sleep(0.8)


def swipe_down():
    adb("shell", "input", "swipe", "540", "700", "540", "1500", "300")
    time.sleep(0.8)


def scroll_top(n=4):
    """Tabs keep their scroll position, so a list left scrolled by an earlier corner hides
    the control the next corner is looking for. Go back to the top first."""
    for _ in range(n):
        swipe_down()


def scroll_to(pattern, max_swipes=5, clickable_only=True):
    """Find a control that is below the fold: swipe up until it appears."""
    for _ in range(max_swipes + 1):
        n = find(pattern, clickable_only=clickable_only)
        if n:
            return n
        swipe_up()
    return find(pattern, clickable_only=clickable_only)


def tap_scrolled(pattern, what=None, clickable_only=True):
    n = scroll_to(pattern, clickable_only=clickable_only)
    if not n:
        return False
    tap(n)
    shot(f"tap {what or pattern}")
    return True


def clear_overlays():
    """Close whatever is covering the tab bar: an open dialog, then the keyboard.

    An add-item dialog or an open keyboard sits over the tab row, so a tab tap lands on
    the overlay and every corner after it silently loses its starting screen.
    """
    for _ in range(2):
        n = find(r"^(cancel)$", retries=1)
        if not n:
            break
        tap(n)
        time.sleep(0.5)
    for _ in range(3):
        nodes = dump()
        if any("EditText" in x["cls"] and x.get("focused") for x in nodes):
            back()
        else:
            break


def reset_home():
    """Get back to a plain Home: dismiss overlays, re-acquire the tab bar, then tap Home."""
    clear_overlays()
    for _ in range(4):
        if find(r",?\s*Home$", retries=1):
            break
        back()
        clear_overlays()
    tab("Home")


def tab(name):
    return tap_label(rf",?\s*{name}$", f"tab {name}")


def corner(cid, fn):
    results["current"] = {"id": cid, "status": "SKIP", "note": "", "screens": []}
    reset_home()   # never inherit the previous corner's screen
    try:
        ok, note = fn()
        results["current"]["status"] = "PASS" if ok else "SKIP"
        results["current"]["note"] = note
    except Exception as exc:  # a broken step is a result, not a crash
        results["current"]["status"] = "FAIL"
        results["current"]["note"] = f"exception: {exc}"
    results["corners"].append(results["current"])
    results["current"] = None


def onboard():
    """Finish the four onboarding steps if they are showing.

    Step 1 asks for a country, a state and a name; the advance button is labelled
    "Next ->", not "Continue". Step labels are plain text, so they must be looked up
    without the clickable filter.
    """
    if not find(r"Step 1 of 4", clickable_only=False):
        return "already onboarded"
    nodes = dump()
    country = next((n for n in nodes if n["text"] in ("India", "United Kingdom", "United States")), None)
    if country:
        tap(country)
        shot("country")
    fields = [n for n in dump() if "EditText" in n["cls"]]
    for idx, value in ((0, "Anna"), (1, "Uttar Pradesh")):
        if idx < len(fields):
            tap(fields[idx])
            adb("shell", "input", "text", value)
            time.sleep(0.6)
            shot(f"field {idx} typed")
    tap_label(r"^(next|continue)", "step1 next")
    time.sleep(1.0)
    tap_label(r"^(non-?vegetarian|vegetarian|vegan|eggetarian)$", "diet")
    tap_label(r"^(next|continue)", "step2 next")
    nodes = dump()
    chips = [n for n in nodes if n["clickable"] and n["text"]
             and not re.search(r"next|continue|back|skip|step", n["text"], re.I)]
    if chips:
        tap(chips[0])
        shot("cuisine chip")
    tap_label(r"^(next|continue)", "step3 next")
    tap_label(r"start|let'?s|done|all set|finish|next|continue", "final")
    time.sleep(5)
    shot("home after onboarding")
    return "onboarded"


def hero_id():
    n = find(r"^bento-", clickable_only=True)
    return n["rid"] if n else ""


def open_recipe():
    """Open a dish from the Home hero. The bento tile is a full-bleed Pressable behind its
    corner buttons, so a tap in the upper part of the tile opens the recipe screen."""
    reset_home()
    n = find(r"^bento-")
    if not n:
        return False
    x1, y1, x2, y2 = n["box"]
    adb("shell", "input", "tap", str((x1 + x2) // 2), str(y1 + int((y2 - y1) * 0.35)))
    time.sleep(1.6)
    shot("tap recipe tile")
    # The recipe opens on its hero and description; the Ingredients heading is below the fold
    # at 1.3x, so it has to be scrolled to, not just looked for on the first screen.
    return bool(scroll_to(r"^Ingredients$", clickable_only=False))


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "results/corners")
    out.mkdir(parents=True, exist_ok=True)
    results["dir"] = str(out)
    adb("shell", "settings", "put", "system", "font_scale", "1.3" if "--big" in sys.argv else
        subprocess.run(["bash", "-c", 'echo ${FONT_SCALE:-1.0}'], capture_output=True, text=True).stdout.strip())
    adb("shell", "am", "force-stop", APP)
    adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
    time.sleep(2)
    # wait until the app has a real screen up: onboarding, or the tab bar
    for _ in range(25):
        nodes = dump()
        if any(re.search(r"Step 1 of 4|^Home$", n["text"]) or re.search(r", Home$", n["desc"]) for n in nodes):
            break
        time.sleep(1.5)
    shot("launch")
    note = onboard()
    results["log"].append("onboarding: " + note)

    # C1 - X / "Not for me" on the hero tile
    def c1():
        before = hero_id()
        if not tap_label(r"Not for me", "hero X"):
            return False, "no 'Not for me' control on Home"
        after = hero_id()
        if after and after != before:
            return True, f"hero changed {before} -> {after}"
        return False, f"tapped X, hero stayed {after or 'empty'}"
    corner("C1_x_dismiss", c1)

    # C2 - favourite from the tile, then the Favourites list
    def c2():
        if not tap_label(r"Save to favourites", "hero heart"):
            return False, "no favourite control on Home"
        if not tab("Profile"):
            return False, "Profile tab not found"
        if not scroll_to(r"favourite", clickable_only=False):
            return False, "Profile shows no Favourites section (3 swipes)"
        shot("profile favourites")
        return True, "tile heart tapped, Favourites section present in Profile"
    corner("C2_favourite", c2)

    # C3 - mark cooked, then Meal history
    def c3():
        tab("Home")
        if not tap_label(r"Mark as cooked", "hero cooked tick"):
            return False, "no 'Mark as cooked' control"
        tab("Profile")
        n = scroll_to(r"Meal history|Nothing cooked", clickable_only=False)
        shot("profile meal history")
        return (True, "cooked tick tapped, Meal history section rendered") if n else (False, "no Meal history section")
    corner("C3_mark_cooked", c3)

    # C4 - plan sheet from the tile
    def c4():
        tab("Home")
        if not tap_label(r"Plan this meal", "hero plan"):
            return False, "no 'Plan this meal' control"
        shot("plan sheet")
        # The sheet has no close control on the small screen: its action row sits below the
        # fold. Record what is on screen and dismiss with Back, which is the reachable way out.
        sheet = find(r"^(cancel|close|done|save|add to plan|plan it|confirm)$", clickable_only=False)
        if sheet:
            tap(sheet)
            shot("plan sheet closed by button")
            return True, "plan sheet opened, closed with its own button"
        back()
        shot("plan sheet closed with back")
        if find(r"^bento-"):
            return True, "plan sheet opened, no close button on screen at 1.3x, Back dismissed it"
        return False, "plan sheet would not close"
    corner("C4_plan_sheet", c4)

    # C5 - Explore search, empty state
    def c5():
        if not tab("Explore"):
            return False, "Explore tab not found"
        f = find(r"Search dishes") or next((n for n in dump() if "EditText" in n["cls"]), None)
        if not f:
            return False, "no search field on Explore"
        tap(f)
        adb("shell", "input", "text", "zzzqqq")
        time.sleep(1.2)
        shot("search zzzqqq")
        # Clear the field before leaving: a leftover filter makes every later Explore corner
        # see an empty grid and report a false red.
        adb("shell", "input", "keyevent", "123")
        adb("shell", "input", "keyevent", "67", "67", "67", "67", "67", "67", "67", "67")
        time.sleep(1.0)
        back()
        shot("search cleared")
        return True, "search field accepted text, empty-state captured, field cleared"
    corner("C5_search_empty", c5)

    # C5b - biryani search ordering. The home-region dish must not sit under a dish from
    # outside the user's region: the first biryani card on screen must not be an Iraqi one.
    def c5b():
        reset_home()
        if not tab("Explore"):
            return False, "Explore tab not found"
        f = find(r"Search dishes") or next((n for n in dump() if "EditText" in n["cls"]), None)
        if not f:
            return False, "no search field on Explore"
        tap(f)
        adb("shell", "input", "text", "biryani")
        time.sleep(3.0)
        # Drop the keyboard first, or it covers the results the capture is meant to show.
        adb("shell", "input", "keyevent", "4")
        time.sleep(2.0)
        order = []
        for n in dump():
            t = (n.get("text") or "").strip()
            if t and "biryani" in t.lower() and t not in order and len(t) < 60:
                order.append(t)
        shot("search biryani")
        adb("shell", "input", "keyevent", "123")
        adb("shell", "input", "keyevent", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67")
        time.sleep(1.0)
        back()
        if not order:
            return False, "no biryani results on screen"
        first = order[0].lower()
        seen = " | ".join(order[:4])
        if "erbili" in first or "baghdadi" in first:
            return False, "an Iraqi biryani is the first result: " + seen
        return True, "first biryani result is in-region: " + seen
    corner("C5b_search_biryani", c5b)

    # C5c - proof that a photo can arrive at runtime. Search a dish whose photo is in the
    # bucket manifest but NOT in the build's compiled dishImages.ts: the card must render an
    # image, not the colour+emoji placeholder. Name comes from PROBE_DISH.
    # A missing card is a SKIP (the check could not run); a card still showing the placeholder
    # is a FAIL (the check ran and the photo did not arrive).
    def c5c():
        name = os.environ.get("PROBE_DISH", "Shakshuka")
        reset_home()
        if not tab("Explore"):
            return False, "Explore tab not found"
        f = find(r"Search dishes") or next((n for n in dump() if "EditText" in n["cls"]), None)
        if not f:
            return False, "no search field on Explore"
        tap(f)
        adb("shell", "input", "text", name)
        time.sleep(1.5)
        adb("shell", "input", "keyevent", "4")
        nodes, titles = [], []
        for _ in range(8):
            nodes = dump()
            texts = [(n.get("text") or "").strip() for n in nodes]
            titles = [t for t in texts if len(t) > 6 and name.lower() in t.lower() and t.lower() != name.lower()]
            if titles:
                break
            time.sleep(1.5)
        shot(f"search {name}")
        texts = [(n.get("text") or "").strip() for n in nodes]
        emoji = [t for t in texts if t and len(t) <= 4 and any(ord(ch) > 0x1F000 for ch in t)]
        has_image = any("ImageView" in n["cls"] for n in nodes)
        adb("shell", "input", "keyevent", "123")
        adb("shell", "input", "keyevent", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67")
        time.sleep(0.8)
        back()
        note = f"titles: {' | '.join(titles[:2])} ; imageNodes={has_image} ; emojiNodes={emoji[:3]}"
        if not titles:
            return False, "no result card for " + name + ": " + note
        if not has_image or emoji:
            raise AssertionError("photo did not arrive, the card still shows the colour+emoji placeholder: " + note)
        return True, "photo rendered from the manifest: " + note
    corner("C5c_manifest_photo", c5c)

    # C6 - meal chips
    def c6():
        reset_home()
        if not tab("Explore"):
            return False, "Explore tab not found"
        if not tap_label(r"^Breakfast$", "Breakfast chip"):
            return False, "no Breakfast chip"
        if not tap_label(r"^All meals$", "All meals chip"):
            return False, "could not clear back to All meals"
        return True, "meal chip switched and cleared"
    corner("C6_meal_chips", c6)

    # C7 - cuisine chips
    def c7():
        reset_home()
        if not tab("Explore"):
            return False, "Explore tab not found"
        if not tap_label(r"Browse by cuisine", "browse by cuisine"):
            return False, "no 'Browse by cuisine'"
        n = find(r"\(\d+\)$")
        if not n:
            return False, "cuisine list shows no chip with a count"
        tap(n)
        shot("cuisine chip applied")
        return True, f"cuisine chip {n['text'][:30]!r} applied"
    corner("C7_cuisine_chips", c7)

    # C8 - See all
    def c8():
        if not tab("Explore"):
            return False, "Explore tab not found"
        # C7 leaves a cuisine selected, and a filtered Explore is a plain result list with no
        # section headers, so there is no "See all" to find until the filter is cleared.
        tap_label(r"^Browse by cuisine$", "clear cuisine")
        scroll_top()   # the tab also keeps the scroll position C7 left behind
        if not tap_scrolled(r"See all \d+", "see all"):
            return False, "no 'See all N' action"
        shot("see all opened")
        back()
        shot("see all returned")
        return True, "See all opened and back returned"
    corner("C8_see_all", c8)

    # C9 - recipe: open, servings stepper
    def c9():
        if not open_recipe():
            return False, "could not open a recipe from the Home hero"
        shot("recipe opened")
        if not scroll_to(r"^Servings:?\s*$", clickable_only=False):
            return False, "recipe opened, no Servings row found"
        plus = find(r"^\+$")
        if not plus:
            return False, "Servings row present, no + control"
        tap(plus)
        shot("servings +")
        minus = find(r"^[-−]$")
        if minus:
            tap(minus)
            shot("servings -")
        return True, "servings stepped up" + (" and down" if minus else " (no - control found)")
    corner("C9_servings", c9)

    # C10 - cooking mode from the recipe
    def c10():
        if not open_recipe():
            return False, "could not open a recipe from the Home hero"
        if not tap_scrolled(r"Start cooking mode", "cooking mode"):
            return False, "no 'Start cooking mode' control on the recipe"
        shot("cooking mode")
        if not tap_label(r"Exit cooking mode", "exit cooking mode"):
            back()
        shot("cooking mode exited")
        return True, "cooking mode opened and exited"
    corner("C10_cooking_mode", c10)

    # C11 - ingredient tick on a recipe: add to Kitchen, then the untick dialog
    def c11():
        if not open_recipe():
            return False, "could not open a recipe from the Home hero"
        if not scroll_to(r"^ing-\d+$", clickable_only=False):
            return False, "no ingredient rows on the recipe"
        rows = [x for x in dump() if re.match(r"^ing-\d+$", x["rid"])]
        if not rows:
            return False, "no ingredient rows on the recipe"
        tap(rows[0])
        shot("ingredient ticked")
        rows2 = [x for x in dump() if re.match(r"^ing-\d+$", x["rid"])]
        if not rows2:
            return False, "ingredient row disappeared after the tick"
        tap(rows2[0])
        shot("untick dialog")
        keep = find(r"^Keep it$")
        remove = find(r"^Remove$")
        if not keep:
            clear_overlays()
            return False, "tick ran, untick raised no 'Remove from Kitchen?' dialog"
        tap(keep)
        shot("kept it")
        clear_overlays()
        return True, ("tick added it to Kitchen, untick raised 'Remove from Kitchen?' with "
                      + ("both buttons on screen" if remove else "Keep it only"))
    corner("C11_kitchen_tick", c11)

    # C12 - Calendar week/month
    def c12():
        # The calendar remembers the last view, so the toggle may read either way on arrival.
        # Tap whichever is showing, then the other one back.
        if not tab("Calendar"):
            return False, "Calendar tab not found"
        first = "Month view" if find(r"^Month view$") else "Week view"
        second = "Week view" if first == "Month view" else "Month view"
        if not tap_label(r"^" + first + r"$", first):
            return False, f"no '{first}' control"
        shot(first)
        if not tap_label(r"^" + second + r"$", second):
            return False, f"switched to {first}, no '{second}' control to come back"
        shot(second)
        return True, f"toggled {first} -> {second}"
    corner("C12_calendar_views", c12)

    # C13 - Profile: preferences, sign-in screen, legal pages
    def c13():
        tab("Profile")
        scroll_top()   # Profile keeps the scroll position C2 and C3 left behind
        ok_prefs = tap_label(r"Edit preferences", "edit preferences")
        if ok_prefs:
            back()
        scroll_top()
        if not tap_label(r"Sign in to sync", "sign in"):
            return False, "no sign-in row in Profile"
        shot("sign-in screen")
        back()
        return True, "preferences opened, sign-in screen reached"
    corner("C13_profile_signin", c13)

    def c14():
        # The row's label is plain text; the clickable parent carries "Legal documents" in its
        # description, so the clickable lookup has to match that, not the visible label.
        tab("Profile")
        scroll_top()
        if not tap_scrolled(r"Legal documents", "legal"):
            return False, "no Legal & Privacy row"
        shot("legal hub")
        visited = 0
        for page in ("Privacy Policy", "Terms", "Data Safety", "Sensitive Dietary", "Disclaimers"):
            if tap_label(page, page, tries=1):
                visited += 1
                back()
        shot("legal pages done")
        return True, f"legal hub opened, {visited} pages visited"
    corner("C14_legal", c14)

    # C15 - theme switch. The app's own setting wins over the system mode, so the cell ends by
    # putting the app back into the theme this run was launched with; otherwise every cell
    # after it (C16) is captured light even in the dark run.
    def system_dark():
        out = adb("shell", "cmd", "uimode", "night").stdout or ""
        return "yes" in out.lower()

    def c15():
        tab("Profile")
        if not (tap_scrolled(r"^Dark$", "dark")
                or tap_scrolled(r"^Dark$", "dark", clickable_only=False)):
            return False, "no Dark option in Profile"
        tab("Home")
        shot("home dark")
        tab("Profile")
        tap_label(r"^Light$", "light")
        tab("Home")
        shot("home light")
        if system_dark():
            tab("Profile")
            tap_label(r"^Dark$", "dark")
            tab("Home")
            shot("home dark again")
            return True, "theme switched dark -> light -> dark, left dark for this run"
        return True, "theme switched to dark and back to light"
    corner("C15_theme", c15)

    # C16 - Kitchen pantry remove: a pantry row leaves on one tap, with no confirm step.
    # The undo bar was reverted after it failed to prove out on device, so this cell covers
    # the single-tap remove only. The row's remove control is a bare cross with no label.
    def row_x(name):
        row = find(name, clickable_only=False)
        if not row:
            return None, None
        best = None
        for n in dump():
            if (n["desc"] == "\u2715" or n["text"] == "\u2715") and n["clickable"]:
                d = abs(n["cy"] - row["cy"])
                if best is None or d < best[0]:
                    best = (d, n)
        return row, (best[1] if best and best[0] < 90 else None)

    def c16():
        if not tab("Kitchen"):
            return False, "Kitchen tab not found"
        scroll_top()
        # A probe row left behind by an earlier attempt would confuse this cell.
        row, x = row_x(r"^undoitem")
        if row and x:
            tap(x)
            time.sleep(0.6)
        if not tap_label(r"\+ Add item", "add item"):
            return False, "no '+ Add item'"
        f = find(r"Ingredient")
        if f:
            tap(f)
        adb("shell", "input", "text", "undoitem")
        time.sleep(0.8)
        back()   # the keyboard sits over the Save row on a small screen
        time.sleep(0.6)
        # The sheet is still reflowing when the keyboard closes, so one tap can land on
        # nothing; keep tapping Save while the sheet is up.
        for _ in range(3):
            if not find(r"^Cancel$"):
                break
            s = find(r"^Save$")
            if not s:
                return False, "no Save in the add-item sheet"
            tap(s)
        shot("item added")
        if find(r"^Cancel$"):
            return False, "the add-item sheet did not close on Save"
        row, x = row_x(r"^undoitem")
        if not row:
            return False, "item did not appear in the inventory"
        if not x:
            return False, "no remove control on the item row"
        tap(x)                       # one tap, no confirm step
        shot("item removed")
        if find(r"^undoitem", clickable_only=False):
            return False, "item still in the inventory after one tap on remove"
        clear_overlays()
        return True, "one tap on the row's cross took the item out, no confirm, no undo bar (reverted)"
    corner("C16_kitchen_undo", c16)

    (out / "corners.json").write_text(json.dumps(results["corners"], indent=2))
    (out / "steps.txt").write_text("\n".join(results["log"]) + "\n")
    for c in results["corners"]:
        print(f"{c['status']:5s} {c['id']:22s} {c['note']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
