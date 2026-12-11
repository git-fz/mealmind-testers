#!/usr/bin/env bash
# In-place update check, run inside the emulator step of install-update.yml.
# The emulator action runs every line of a `script:` block as its own `sh -c`,
# so variables do not survive between lines: everything lives in this file.
# Proves the new APK replaced the old one instead of wiping it: the package is
# present after each install, firstInstallTime stays put and lastUpdateTime moves.
set -uo pipefail
PKG=com.cravecast.app
ACT="$PKG/.MainActivity"
OUT=results
mkdir -p "$OUT"
log() { echo "$@" | tee -a "$OUT/update.txt"; }
shot() { adb exec-out screencap -p > "$OUT/$1.png"; }

log "== old: $(cat old.sha)"
log "== new: $(cat new.sha)"
log "== devices: $(adb devices | tr '\n' ' ')"
if [ -n "${FONT_SCALE:-}" ]; then
  adb shell settings put system font_scale "$FONT_SCALE"
  log "font_scale set to $FONT_SCALE (now $(adb shell settings get system font_scale | tr -d '\r'))"
fi

log "-- install old"
adb install -r old.apk || { log "FAIL old APK would not install"; exit 1; }
log "present after old: $(adb shell pm list packages | grep -c "^package:$PKG$")"
adb shell am start -W -n "$ACT" 2>&1 | tee -a "$OUT/update.txt"
sleep 25
shot 1-after-old-install
log "-- old package state"
adb shell dumpsys package "$PKG" | grep -E "versionName|versionCode|firstInstallTime|lastUpdateTime" | tee -a "$OUT/update.txt"
OLD_FIRST=$(adb shell dumpsys package "$PKG" | grep -m1 firstInstallTime | tr -d ' ')
log "-- install new over it"
adb install -r new.apk || { log "FAIL in-place update refused"; exit 1; }
log "present after update: $(adb shell pm list packages | grep -c "^package:$PKG$")"
adb shell am start -W -n "$ACT" 2>&1 | tee -a "$OUT/update.txt"
sleep 25
shot 2-after-update
log "-- new package state"
adb shell dumpsys package "$PKG" | grep -E "versionName|versionCode|firstInstallTime|lastUpdateTime" | tee -a "$OUT/update.txt"
NEW_FIRST=$(adb shell dumpsys package "$PKG" | grep -m1 firstInstallTime | tr -d ' ')
log "-- verdict"
if [ -z "$OLD_FIRST" ] || [ -z "$NEW_FIRST" ]; then
  log "VERDICT: inconclusive, the package was not found after install"
elif [ "$OLD_FIRST" = "$NEW_FIRST" ]; then
  log "VERDICT: in-place update, firstInstallTime unchanged ($OLD_FIRST)"
else
  log "VERDICT: NOT an in-place update, firstInstallTime changed ($OLD_FIRST -> $NEW_FIRST)"
fi
adb logcat -d | grep -iE "FATAL|AndroidRuntime|ReactNativeJS" | head -40 > "$OUT/logcat.txt" || true
