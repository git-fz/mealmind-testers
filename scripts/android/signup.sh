#!/usr/bin/env bash
# Clean install, then a brand new account created in the app, sign out, sign back in.
# Emulator evidence, not hardware evidence.
set -u
adb uninstall com.cravecast.app >/dev/null 2>&1 || true
adb install app.apk || { echo "::error::install failed"; exit 1; }
mkdir -p results/signup
python3 scripts/android/signup.py results/signup --email "$SIGNUP_EMAIL" --password "$SIGNUP_PASSWORD" || true
cp app.sha results/signup/ 2>/dev/null || true
cat results/signup/signup.json 2>/dev/null | head -60
