#!/usr/bin/env python3
"""Capture Home the instant it is reachable, to see what fills the hero slot while
the recommendation pool resolves.

Usage: python3 scripts/android/home_load.py <results dir> [--app-id com.cravecast.app]

It installs nothing: the APK must already be at ./app.apk and the device booted.
It finishes the four onboarding steps (synthetic name "Anna"), then, on the final
tap, takes a burst of screenshots with a millisecond timestamp each, so the frames
between "onboarding done" and "dishes on Home" are kept. No uiautomator dump is
used for the burst: a hidden placeholder is not in the accessibility tree, so the
frames themselves are the evidence.

Writes <results dir>/load-NN.png + timings.tsv (frame, epoch ms, screen state).
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

APP_ID = "com.cravecast.app"
BURST = 40


def sh(args, timeout=90):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


def adb(*args, timeout=90):
    return sh(["adb", *args], timeout=timeout)


def dump():
    adb("shell", "uiautomator", "dump", "/sdcard/w.xml")
    out = adb("shell", "cat", "/sdcard/w.xml").stdout
    nodes = []
    for m in re.finditer(r"<node[^>]*>", out):
        tag = m.group(0)
        def attr(name):
            a = re.search(name + r'="([^"]*)"', tag)
            return a.group(1) if a else ""
        b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tag)
        if not b:
            continue
        x1, y1, x2, y2 = (int(v) for v in b.groups())
        nodes.append({
            "text": attr("text"), "desc": attr("content-desc"), "cls": attr("class"),
            "rid": attr("resource-id"), "clickable": attr("clickable") == "true",
            "cx": (x1 + x2) // 2, "cy": (y1 + y2) // 2, "b": (x1, y1, x2, y2),
        })
    return nodes


def tap(x, y):
    adb("shell", "input", "tap", str(x), str(y))


def find(nodes, pattern, clickable_only=True):
    rx = re.compile(pattern, re.I)
    for n in nodes:
        if clickable_only and not n["clickable"]:
            continue
        if rx.search(n["text"]) or rx.search(n["desc"]):
            return n
    return None


def wait_for(pattern, tries=40, delay=0.5):
    rx = re.compile(pattern, re.I)
    for _ in range(tries):
        nodes = dump()
        for n in nodes:
            if rx.search(n["text"]) or rx.search(n["desc"]):
                return nodes
        time.sleep(delay)
    return None


def shot(path):
    with open(path, "wb") as fh:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=fh, timeout=60)


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "results/homeload")
    out.mkdir(parents=True, exist_ok=True)
    adb("shell", "settings", "put", "system", "font_scale",
        os.environ.get("FONT_SCALE", "1.3"))
    adb("shell", "am", "force-stop", APP_ID)
    adb("shell", "am", "start", "-W", "-n", f"{APP_ID}/.MainActivity")
    time.sleep(3)

    log = []

    def step(name, pattern, taps=1):
        nodes = wait_for(pattern, tries=30)
        if not nodes:
            log.append(f"MISS {name}: no screen matching {pattern!r}")
            return False
        log.append(f"OK {name}")
        return True

    # Step 1: name
    if not step("step1", r"Step 1 of 4"):
        (out / "timings.tsv").write_text("\n".join(log) + "\n")
        return 1
    nodes = dump()
    field = None
    for n in nodes:
        if "EditText" in n["cls"]:
            field = n
            break
    if field:
        tap(field["cx"], field["cy"])
        time.sleep(0.6)
        adb("shell", "input", "text", "Anna")
        time.sleep(0.6)
    nodes = dump()
    nxt = find(nodes, r"^(continue|next)$") or find(nodes, r"continue|next")
    if nxt:
        tap(nxt["cx"], nxt["cy"])
    time.sleep(1.2)

    # Step 2: diet
    step("step2", r"Step 2 of 4")
    nodes = dump()
    diet = find(nodes, r"^(non-?vegetarian|vegetarian|vegan|eggetarian)$")
    if diet:
        tap(diet["cx"], diet["cy"])
        time.sleep(0.8)
    nodes = dump()
    nxt = find(nodes, r"continue|next")
    if nxt:
        tap(nxt["cx"], nxt["cy"])
    time.sleep(1.2)

    # Step 3: cuisines
    step("step3", r"Step 3 of 4")
    nodes = dump()
    chips = [n for n in nodes if n["clickable"] and n["text"]
             and not re.search(r"continue|next|back|skip", n["text"], re.I)]
    if chips:
        tap(chips[0]["cx"], chips[0]["cy"])
        time.sleep(0.8)
    nodes = dump()
    nxt = find(nodes, r"continue|next")
    if nxt:
        tap(nxt["cx"], nxt["cy"])
    time.sleep(1.2)

    # Step 4: the final tap, then burst immediately
    step("step4", r"Step 4 of 4|All set")
    nodes = dump()
    go = (find(nodes, r"start|let'?s|done|all set|cook|finish")
          or find(nodes, r"continue|next"))
    if not go:
        log.append("MISS final button")
        (out / "timings.tsv").write_text("\n".join(log) + "\n")
        return 1
    tap(go["cx"], go["cy"])
    t0 = time.time()
    for i in range(BURST):
        ms = int((time.time() - t0) * 1000)
        shot(out / f"load-{i:02d}.png")
        log.append(f"frame\t{i:02d}\t{ms}")
    time.sleep(6)
    shot(out / "settled.png")
    log.append("frame\tsettled")
    (out / "timings.tsv").write_text("\n".join(log) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
