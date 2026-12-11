#!/usr/bin/env bash
# Installs app.apk, finishes onboarding, bursts screenshots of Home.
# See scripts/android/home_load.py. Emulator evidence, not hardware evidence.
set -u
adb install -r app.apk || { echo "::error::install failed"; exit 1; }
mkdir -p results/homeload
python3 scripts/android/home_load.py results/homeload || true
cp app.sha results/homeload/ 2>/dev/null || true
ls -la results/homeload | head -5
