#!/usr/bin/env bash
# Installs app.apk and runs the deterministic corner walk. Emulator evidence, not hardware.
set -u
adb install -r app.apk || { echo "::error::install failed"; exit 1; }
mkdir -p results/corners
python3 scripts/android/corners.py results/corners || true
cp app.sha results/corners/ 2>/dev/null || true
ls results/corners | head -5
