#!/bin/bash
# Records one version of the app twice on a USB-connected iPhone:
#   1. a screen recording (measurements/media/<name>.mov), with the app launched by devicectl
#   2. an Instruments trace without screen capture (measurements/media/<name>.trace)
# The screen capture changes the frame pacing of stock RN Animated, so the metrics come from the
# second run. Both runs use the HUD off and a 3 s start delay.
#
# Usage: tools/record.sh <device-udid> <animated|reanimated> <name> [extra launch arguments]
# Example: tools/record.sh <udid> animated animated-120hz -benchAnimatedFrameRate 120
# The Exact app: BUNDLE_ID=com.example.exactbouncingballs tools/record.sh <udid> exact exact
# (it ignores the launch arguments; its 3 s start delay is built in).
#
# Needs the Release build of the app installed on the iPhone, and tools/make_recorder_app.sh.
set -u
DIR="$(cd "$(dirname "$0")/.." && pwd)"
DEVICE="$1"; MODE="$2"; NAME="$3"; shift 3
RECORDER="$DIR/build/iOSScreenRecorder.app"
OUT="$DIR/media"
BUNDLE_ID="${BUNDLE_ID:-com.example.bouncingballs}"
ARGS=(-benchMode "$MODE" -benchMeters off -benchHud off -benchStartDelay 3000 "$@")
mkdir -p "$OUT"

# The screen capture delivers no frames ("Cannot Record") while the phone's screen sleeps.
# A launch wakes it; the app is closed again before the recording starts.
xcrun devicectl device process launch --device "$DEVICE" --terminate-existing --json-output "$OUT/$NAME.wake.json" "$BUNDLE_ID" >/dev/null 2>&1
sleep 3
WAKE_PID=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['result']['process']['processIdentifier'])" "$OUT/$NAME.wake.json")
xcrun devicectl device process terminate --device "$DEVICE" --pid "$WAKE_PID" >/dev/null 2>&1
rm -f "$OUT/$NAME.wake.json"
sleep 2

echo "== $NAME: screen recording"
rm -f "$OUT/$NAME.mov" "$OUT/$NAME.rec.log" "$OUT/$NAME.launch.json"
xcrun devicectl device info lockState --device "$DEVICE" >/dev/null 2>&1
open -W -n --stdout "$OUT/$NAME.rec.log" --stderr "$OUT/$NAME.rec.log" "$RECORDER" --args "$OUT/$NAME.mov" 44 &
RECORDER_PID=$!
for _ in $(seq 1 240); do grep -q START "$OUT/$NAME.rec.log" 2>/dev/null && break; sleep 0.25; done
if ! grep -q START "$OUT/$NAME.rec.log"; then
  echo "The screen recorder did not start:"; cat "$OUT/$NAME.rec.log"; kill "$RECORDER_PID"; exit 1
fi
sleep 1
xcrun devicectl device process launch --device "$DEVICE" --terminate-existing \
  --json-output "$OUT/$NAME.launch.json" "$BUNDLE_ID" -- "${ARGS[@]}" >/dev/null
wait "$RECORDER_PID"
PID=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['result']['process']['processIdentifier'])" "$OUT/$NAME.launch.json")
xcrun devicectl device process terminate --device "$DEVICE" --pid "$PID" >/dev/null 2>&1
grep -E "START|STOP|error" "$OUT/$NAME.rec.log"
sleep 4

echo "== $NAME: Instruments"
rm -rf "$OUT/$NAME.trace"
xcrun devicectl device info lockState --device "$DEVICE" >/dev/null 2>&1
xcrun xctrace record --device "$DEVICE" --template 'Animation Hitches' --instrument 'Activity Monitor' \
  --time-limit 40s --no-prompt --output "$OUT/$NAME.trace" --launch -- "$BUNDLE_ID" "${ARGS[@]}"
