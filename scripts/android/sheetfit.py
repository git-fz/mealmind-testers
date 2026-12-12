#!/usr/bin/env python3
"""Prove the bottom sheets keep their action row on screen at two screen sizes.

Usage: python3 scripts/android/sheetfit.py <results dir>

For each of two sizes (the short 1080x1920 phone where the row used to be cut off, and a tall
1080x2400 one) it opens the plan sheet, the share sheet and the reminder sheet, screenshots each,
and records the reported bounds of the primary action so the proof is a number, not an impression.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import storeshots as S

SIZES = (("short", "1080x1920"), ("tall", "1080x2400"))
out_rows = []


def shot(name):
    d = Path(S.state["dir"])
    path = d / f"{name}.png"
    with open(path, "wb") as fh:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=fh, timeout=60)
    (d / f"{name}.xml").write_text(S.adb("shell", "cat", "/sdcard/w.xml").stdout)
    return path.name


def label_bounds(label, nodes):
    """The bottom-most match is the pinned action row: a header close control carries the same
    label, and measuring that one would prove nothing."""
    hits = [n for n in nodes if (n["desc"] or "") == label or (n["text"] or "") == label]
    if not hits:
        return {"label": label, "box": None, "height_px": 0, "on_screen": False}
    n = max(hits, key=lambda x: x["box"][1])
    x1, y1, x2, y2 = n["box"]
    return {"label": label, "box": [x1, y1, x2, y2], "height_px": max(0, y2 - y1),
            "on_screen": y2 > y1 and y1 < 2400 and y2 <= 2400, "matches": len(hits)}


def set_size(size):
    S.adb("shell", "wm", "size", size)
    time.sleep(2.0)
    S.adb("shell", "am", "force-stop", S.APP)
    S.adb("shell", "am", "start", "-n", S.MAIN)
    time.sleep(6)
    S.ensure_app()


def open_plan_sheet():
    S.tab("Home")
    time.sleep(2.0)
    plan = S.find(r"^Plan this meal$", retries=3)
    if not plan:
        return False
    S.tap(plan)
    time.sleep(3.5)
    return bool(S.find(r"^Plan this dish$", retries=2))


def open_share_sheet():
    S.tab("Calendar")
    time.sleep(2.0)
    share = S.find(r"^Share your calendar$", retries=3)
    if not share:
        return False
    S.tap(share)
    time.sleep(3.0)
    return bool(S.find(r"^Share calendar$", retries=2))


def open_reminder_sheet():
    """The reminder sheet needs a planned meal, so plan one first through the pinned Plan row."""
    S.tab("Home")
    time.sleep(2.0)
    plan = S.find(r"^Plan this meal$", retries=3)
    if plan:
        S.tap(plan)
        time.sleep(3.5)
        btn = S.find(r"^Plan$", retries=2)
        if btn:
            S.tap(btn)
            time.sleep(4.0)
    S.close_sheets()
    S.tab("Calendar")
    time.sleep(2.5)
    rem = S.find(r"^Reminder$", retries=3)
    for _ in range(3):
        if rem:
            break
        S.scroll_down(400)
        rem = S.find(r"^Reminder$", retries=2)
    if not rem:
        return False
    S.tap(rem)
    time.sleep(3.0)
    return bool(S.find(r"^Save reminder$|^Remove reminder$", retries=2))


def run_size(tag, size):
    set_size(size)
    for sheet, opener, primary in (
        ("plan", open_plan_sheet, ("Plan", "Cancel")),
        ("share", open_share_sheet, ("Close",)),
        ("reminder", open_reminder_sheet, ("Save reminder", "Cancel")),
    ):
        ok = opener()
        nodes = S.dump()
        row = {"size": tag, "wm": size, "sheet": sheet, "opened": ok,
               "file": shot(f"{tag}-{sheet}") if ok else None,
               "actions": [label_bounds(lbl, nodes) for lbl in primary]}
        out_rows.append(row)
        print(json.dumps(row))
        S.close_sheets()
        close = S.find(r"^Close$", retries=1)
        if close:
            S.tap(close)
        time.sleep(1.5)
    S.adb("shell", "wm", "size", "reset")
    time.sleep(2.0)


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "results/sheetfit")
    out.mkdir(parents=True, exist_ok=True)
    S.state["dir"] = str(out)
    S.adb("shell", "am", "start", "-n", S.MAIN)
    time.sleep(6)
    S.dismiss_system_dialog()
    S.ensure_app()
    if not S.onboard():
        (out / "diag.txt").write_text("\n".join(S.state["diag"]) + "\n")
        raise SystemExit("onboarding did not reach Home")
    for tag, size in SIZES:
        run_size(tag, size)
    (out / "sheetfit.json").write_text(json.dumps(out_rows, indent=2))
    (out / "diag.txt").write_text("\n".join(S.state["diag"]) + "\n")
    bad = [f"{r['size']}-{r['sheet']}" for r in out_rows
           if not r["opened"] or not all(a["on_screen"] for a in r["actions"])]
    print("rows:", len(out_rows), "bad:", bad)
    if bad:
        raise SystemExit("action row not on screen: " + ", ".join(bad))
    return 0


if __name__ == "__main__":
    sys.exit(main())
