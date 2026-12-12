#!/usr/bin/env python3
"""Fresh signup end to end: a brand new account, created in the app on a clean install,
landing on Home with a real dish, then sign out and sign back in.

Usage: python3 scripts/android/signup.py <results dir> --email <email> --password <pw>

Records one screenshot per step plus signup.json:
{"steps": [{"step": "...", "ok": true, "note": "..."}], "email": "..."}
A stranger's path is the thing under test, so a step that needs an email link, an
allowlisted account or an admin action is a FAIL, not a skip.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

APP = "com.cravecast.app"
state = {"n": 0, "dir": "", "steps": [], "log": []}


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


def tab(name):
    n = find(r",?\s*" + name + r"$")
    if not n:
        return False
    tap(n)
    time.sleep(1.2)
    return True


def shot(tag):
    state["n"] += 1
    i = state["n"]
    d = Path(state["dir"])
    with open(d / f"{i:02d}-{tag}.png", "wb") as fh:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=fh, timeout=60)
    state["log"].append(f"{i:02d} {tag}")
    return i


def step(name, ok, note=""):
    entry = {"step": name, "ok": bool(ok), "note": note, "screen": shot(name)}
    state["steps"].append(entry)
    print(json.dumps(entry))
    return entry


def texts(nodes=None):
    return [(n["text"] or "").strip() for n in (nodes or dump())]


def onboard():
    if not find(r"Step 1 of 4", clickable_only=False):
        return "already onboarded"
    nodes = dump()
    country = next((n for n in nodes if n["text"] == "India"), None)
    if country:
        tap(country)
    fields = [n for n in dump() if "EditText" in n["cls"]]
    for idx, value in ((0, "Tester"), (1, "Uttar Pradesh")):
        if idx < len(fields):
            tap(fields[idx])
            adb("shell", "input", "text", value)
            time.sleep(0.6)
    for label in (r"^(next|continue)", r"^(non-?vegetarian|vegetarian|vegan|eggetarian)$", r"^(next|continue)"):
        n = find(label)
        if n:
            tap(n)
        time.sleep(0.8)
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
    return any("ImageView" in n["cls"] and (n["box"][3] - n["box"][1]) > 300 for n in nodes)


def open_auth(mode="signup"):
    if not tab("Profile"):
        return False
    n = find(r"Sign in to sync across devices")
    if not n:
        for _ in range(3):
            adb("shell", "input", "swipe", "540", "1600", "540", "900", "300")
            time.sleep(0.8)
            n = find(r"Sign in to sync across devices")
            if n:
                break
    if not n:
        return False
    tap(n)
    time.sleep(2.0)
    nodes = dump()
    t = " ".join(texts(nodes))
    if mode == "signup" and "Create your account" not in t:
        link = find(r"New here\? Create an account")
        if link:
            tap(link)
            time.sleep(1.5)
    if mode == "signin" and "Welcome back" not in t:
        link = find(r"Have an account\? Sign in")
        if link:
            tap(link)
            time.sleep(1.5)
    return True


def fill_credentials(email, password, confirm_age):
    fields = [n for n in dump() if "EditText" in n["cls"]]
    if len(fields) < 2:
        return False
    # The keyboard shifts the layout, so re-read the fields before every tap: a stale box
    # sent the password into the email field once already.
    tap(fields[0])
    adb("shell", "input", "keyevent", "123")
    adb("shell", "input", "keyevent", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67", "67")
    adb("shell", "input", "text", email)
    time.sleep(0.8)
    back()
    time.sleep(0.5)
    fields = [n for n in dump() if "EditText" in n["cls"]]
    if len(fields) < 2:
        return False
    tap(fields[1])
    time.sleep(0.5)
    adb("shell", "input", "text", password)
    time.sleep(0.8)
    back()  # keyboard away
    time.sleep(0.5)
    filled = [(n["text"] or "") for n in dump() if "EditText" in n["cls"]]
    if len(filled) >= 1 and "@" not in (filled[0] or ""):
        return False
    if confirm_age:
        n = find(r"13 years or older")
        if n:
            tap(n)
            time.sleep(0.5)
    return True


def submit(label):
    n = find(label)
    if not n:
        return False
    tap(n)
    time.sleep(3.0)
    return True


def visible_error():
    nodes = dump()
    errs = [n["text"] for n in nodes if n["text"] and re.search(
        r"invalid|already|error|failed|wrong|too many|not available|could not", n["text"], re.I)]
    return errs[0] if errs else ""


def main():
    args = sys.argv[1:]
    out = Path(args[0] if args else "results/signup")
    out.mkdir(parents=True, exist_ok=True)
    state["dir"] = str(out)
    email = args[args.index("--email") + 1]
    password = args[args.index("--password") + 1]

    adb("shell", "am", "start", "-n", f"{APP}/.MainActivity")
    time.sleep(6)
    onboard()
    step("onboarded", bool(find(r",?\s*Home$")), "guest Home reached")

    if not open_auth("signup"):
        step("auth-screen", False, "no sign-in entry point on Profile")
        (out / "signup.json").write_text(json.dumps(state["steps"], indent=2))
        return 1
    step("auth-screen", "Create your account" in " ".join(texts()), "signup form reached from Profile")

    if not fill_credentials(email, password, confirm_age=True):
        step("fill-form", False, "email and password fields not found")
    else:
        step("fill-form", True, "email and password entered, 13+ confirmed")

    if not submit(r"^Create account$"):
        step("submit-signup", False, "no Create account button")
    else:
        time.sleep(4)
        landed = bool(find(r",?\s*Home$", retries=2))
        err = visible_error()
        step("submit-signup", landed, ("landed on Home" if landed else f"did not land on Home; screen says: {err or 'no error text'}"))

    tab("Home")
    time.sleep(2.5)
    for _ in range(4):
        if hero_has_photo():
            break
        n = find(r"Show me something else")
        if not n:
            break
        tap(n)
        time.sleep(2.0)
    photo = hero_has_photo()
    step("home-after-signup", photo, "Home shows a photographed hero" if photo else "Home hero has no photo")

    # Sign out, then sign back in with the same new account.
    signed_out = False
    if tab("Profile"):
        n = find(r"^Sign out$")
        if not n:
            for _ in range(4):
                adb("shell", "input", "swipe", "540", "1600", "540", "900", "300")
                time.sleep(0.8)
                n = find(r"^Sign out$")
                if n:
                    break
        if n:
            tap(n)
            time.sleep(1.5)
            confirm = find(r"^(sign out|yes|confirm|ok)$")
            if confirm:
                tap(confirm)
            time.sleep(2.5)
            signed_out = True
    step("sign-out", signed_out, "signed out from Profile" if signed_out else "no Sign out control")

    back_ok = False
    time.sleep(2.0)
    # Signing out clears local data and drops the app back to onboarding (by design), so a
    # returning user onboards again before the sign-in form is reachable.
    onboarding_again = onboard()
    step("onboarding-after-signout", onboarding_again == "onboarded" or bool(find(r",?\s*Home$")),
         f"after sign out: {onboarding_again}")
    time.sleep(1.5)
    tab("Profile")
    time.sleep(1.5)
    if open_auth("signin"):
        if fill_credentials(email, password, confirm_age=False):
            if submit(r"^Sign in$"):
                time.sleep(4)
                back_ok = bool(find(r",?\s*Home$", retries=2))
                err = visible_error()
                if not back_ok:
                    step("sign-in-again", False, f"did not land on Home; screen says: {err or 'no error text'}")
    if back_ok:
        step("sign-in-again", True, "signed back in with the same account and landed on Home")

    (out / "signup.json").write_text(json.dumps(state["steps"], indent=2))
    (out / "steps.txt").write_text("\n".join(state["log"]) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
