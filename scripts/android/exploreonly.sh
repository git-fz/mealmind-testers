#!/usr/bin/env bash
# Re-shoots one frame: the Explore scene in both themes, on the current build.
set -u
adb install -r app.apk || { echo "::error::install failed"; exit 1; }
mkdir -p results/store
python3 scripts/android/storeshots.py results/store explore || true
cp app.sha results/store/ 2>/dev/null || true
ls results/store
