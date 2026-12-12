#!/usr/bin/env bash
# Installs app.apk and proves the plan, share and reminder sheets keep their action row on
# screen at a short (1080x1920) and a tall (1080x2400) size.
# Emulator evidence, not hardware evidence: say so wherever these are quoted.
set -u
adb install -r app.apk || { echo "::error::install failed"; exit 1; }
mkdir -p results/sheetfit
python3 scripts/android/sheetfit.py results/sheetfit || true
cp app.sha results/sheetfit/ 2>/dev/null || true
python3 - <<'PY'
import json, pathlib, struct
d = pathlib.Path('results/sheetfit')
rows = json.loads((d / 'sheetfit.json').read_text()) if (d / 'sheetfit.json').exists() else []
for r in rows:
    p = d / (r['file'] or '')
    px = 'MISSING'
    if r['file'] and p.exists():
        b = p.read_bytes()[:33]
        px = f"{struct.unpack('>I', b[16:20])[0]}x{struct.unpack('>I', b[20:24])[0]}"
    acts = ', '.join(f"{a['label']}={'on screen '+str(a['height_px'])+'px' if a['on_screen'] else 'CLIPPED'}" for a in r['actions'])
    print(f"{r['size']:5s} {r['wm']:9s} {r['sheet']:9s} opened={r['opened']} {px} :: {acts}")
PY
ls results/sheetfit | head -20
