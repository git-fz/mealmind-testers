#!/usr/bin/env bash
# Installs app.apk and captures the store screenshot set (six scenes, light and dark).
# Emulator evidence, not hardware evidence: say so wherever these are quoted.
set -u
adb install -r app.apk || { echo "::error::install failed"; exit 1; }
mkdir -p results/store
python3 scripts/android/storeshots.py results/store || true
cp app.sha results/store/ 2>/dev/null || true
python3 - <<'PY'
import json, pathlib, struct
d = pathlib.Path('results/store')
shots = json.loads((d / 'shots.json').read_text()) if (d / 'shots.json').exists() else []
for s in shots:
    p = d / s['file']
    if not p.exists():
        print(f"MISSING {s['file']}")
        continue
    b = p.read_bytes()[:33]
    w, h = struct.unpack('>I', b[16:20])[0], struct.unpack('>I', b[20:24])[0]
    ratio = '9:16' if abs(w / h - 9 / 16) < 0.01 else f'{w}:{h}'
    ok = 320 <= w <= 3840 and 320 <= h <= 3840 and ratio == '9:16'
    print(f"{s['theme']:5s} {s['scene']:12s} {w}x{h} {ratio} {'OK' if ok else 'REJECT'} placeholder={s['placeholder']} loading={s['loading']} :: {s['note']}")
PY
ls results/store | head -20
