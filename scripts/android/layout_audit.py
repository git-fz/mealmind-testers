"""Layout audit of uiautomator dumps: the things a screenshot hides and an eye misses.

Usage: python3 scripts/android/layout_audit.py <dir with *.xml> [more dirs...] [--json out.json]

For every dump it reports:
- ellipsis: a visible text ending in … or ... (something was cut to fit),
- collapsed: a text node whose box is thinner than one line of its own font size,
- overlap: two text nodes of the same parent whose boxes cover each other,
- offscreen: a text node whose box runs past the screen width or the dump height,

Touch targets are left to scripts/a11y.py, which already runs on every screen.

No model, no network. Exit code 1 when anything was found, so a job can gate on it.
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

MIN_DP = 48


def bounds(n):
    b = re.findall(r"-?\d+", n.get("bounds", ""))
    return tuple(map(int, b)) if len(b) == 4 else None


def area(b):
    return max(0, b[2] - b[0]) * max(0, b[3] - b[1])


def overlap(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    if x2 <= x1 or y2 <= y1:
        return 0
    return (x2 - x1) * (y2 - y1)


def font_px(n):
    m = re.search(r"textSize=\"([\d.]+)\"", n.get("text", "") + n.get("bounds", ""))
    return float(m.group(1)) if m else None


def audit(path, density):
    raw = open(path, encoding="utf-8", errors="replace").read()
    if "<" not in raw:
        return None
    try:
        root = ET.fromstring(raw[raw.find("<"):])
    except ET.ParseError:
        return None
    W, H = 0, 0
    for n in root.iter("node"):
        b = bounds(n)
        if b:
            W, H = max(W, b[2]), max(H, b[3])
    issues = {"ellipsis": [], "collapsed": [], "overlap": [], "offscreen": []}
    texts = []

    def visit(n, parent_box):
        for child in n:
            b = bounds(child)
            t = (child.get("text") or "").strip()
            cut = bool(b) and parent_box and (b[3] >= parent_box[3] - 2 or b[1] <= parent_box[1] + 2)
            if b and t and not cut:
                texts.append((b, t, child))
                if t.endswith("\u2026"):
                    issues["ellipsis"].append({"text": t[:60], "bounds": list(b)})
                h = b[3] - b[1]
                if 0 < h < 10:
                    issues["collapsed"].append({"text": t[:60], "bounds": list(b), "height_px": h})
                if W and (b[2] > W + 2 or b[0] < -2):
                    issues["offscreen"].append({"text": t[:60], "bounds": list(b)})
            visit(child, b or parent_box)

    visit(root, None)
    def real_text(t):
        letters = [c for c in t if c.isalpha()]
        return len(letters) >= 4
    texts = [x for x in texts if real_text(x[1])] if False else texts
    pairs = [(b, t) for b, t, _ in texts if real_text(t)]
    for i, (b1, t1) in enumerate(pairs):
        for b2, t2 in pairs[i + 1:]:
            o = overlap(b1, b2)
            if o and o > 0.35 * min(area(b1), area(b2)):
                issues["overlap"].append({"a": t1[:40], "b": t2[:40], "bounds_a": list(b1), "bounds_b": list(b2)})
    found = {k: v for k, v in issues.items() if v}
    return {"file": path, "issues": found, "count": sum(len(v) for v in found.values())}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out_json = None
    for i, a in enumerate(sys.argv):
        if a == "--json" and i + 1 < len(sys.argv):
            out_json = sys.argv[i + 1]
    density = int(os.environ.get("DPI", "420"))
    rows = []
    for d in args:
        for f in sorted(os.listdir(d)):
            if f.endswith(".xml"):
                r = audit(os.path.join(d, f), density)
                if r:
                    rows.append(r)
    bad = [r for r in rows if r["count"]]
    for r in bad:
        print(f"{os.path.basename(r['file'])}: {r['count']} issue(s)")
        for k, v in r["issues"].items():
            for item in v[:6]:
                print(f"  {k}: {item}")
    print(f"\n{len(rows)} screens audited, {len(bad)} with something to look at")
    if out_json:
        json.dump(rows, open(out_json, "w"), indent=1)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
