"""Index the screens of a run: one row per dump, with the title it shows and what it proves.

Usage: python3 scripts/android/screens_index.py <results dir> [--json out.json]

Prints "NNN  title  |  a few words of the screen" so a person can match screens to a
test matrix without opening 40 pictures. No model, no network.
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

# Text that names a screen rather than describing content.
TITLE_HINTS = [
    "Step 1 of 4", "Step 2 of 4", "Step 3 of 4", "Step 4 of 4", "Welcome back", "Sign in",
    "Kitchen", "Calendar", "Profile", "Legal", "Explore", "Search dishes", "Ingredients",
    "Assistant", "Month view", "Week", "Plan", "CraveCast",
]


def texts(path):
    raw = open(path, encoding="utf-8", errors="replace").read()
    if "<" not in raw:
        return []
    try:
        root = ET.fromstring(raw[raw.find("<"):])
    except ET.ParseError:
        return []
    out = []
    for n in root.iter("node"):
        t = (n.get("text") or "").strip()
        if t and t not in out:
            out.append(t)
    return out


def title_of(ts):
    for hint in TITLE_HINTS:
        for t in ts:
            if hint.lower() in t.lower():
                return t[:60]
    return ts[0][:60] if ts else "(no text)"


def main():
    d = sys.argv[1]
    out_json = None
    for i, a in enumerate(sys.argv):
        if a == "--json" and i + 1 < len(sys.argv):
            out_json = sys.argv[i + 1]
    rows = []
    for f in sorted(os.listdir(d)):
        if not f.endswith(".xml"):
            continue
        ts = texts(os.path.join(d, f))
        rows.append({"screen": f[:-4], "title": title_of(ts), "texts": ts[:12]})
    for r in rows:
        print(f"{r['screen']:>4}  {r['title']:<45} | {' / '.join(r['texts'][:5])[:100]}")
    if out_json:
        json.dump(rows, open(out_json, "w"), indent=1)
    print(f"\n{len(rows)} screens")


if __name__ == "__main__":
    main()
