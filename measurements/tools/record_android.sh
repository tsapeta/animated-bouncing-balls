#!/bin/bash
# Records one version of the app twice on a USB-connected Android phone, as record.sh does on iOS:
#   1. a screen recording (measurements/media/<name>.mp4), made by the phone's screenrecord
#   2. a Perfetto trace without screen recording (measurements/media/<name>.pftrace), with the
#      config in tools/android-trace.pbtxt, plus `dumpsys meminfo` after the trace
# Both runs use the HUD off and a 3 s start delay.
#
# Usage: tools/record_android.sh <adb serial> <animated|reanimated|exact> <name>
# `adb devices` shows the serial. Needs the Release builds installed on the phone.
set -u
DIR="$(cd "$(dirname "$0")/.." && pwd)"
SERIAL="$1"; MODE="$2"; NAME="$3"
OUT="$DIR/media"
mkdir -p "$OUT"
a() { adb -s "$SERIAL" "$@"; }

if [ "$MODE" = exact ]; then
  PKG=com.example.exactbouncingballs
  START="am start -W -n $PKG/dev.exact.app.MainActivity"   # its 3 s start delay is built in
else
  PKG=com.example.bouncingballs
  START="am start -W -a android.intent.action.VIEW -d 'bouncingballs://$MODE?meters=off&hud=off&delay=3000' $PKG"
fi

# Keep the screen on while the phone is on USB during the runs, and restore the setting after.
STAY_ON=$(a shell settings get global stay_on_while_plugged_in | tr -d '\r')
trap 'a shell settings put global stay_on_while_plugged_in "$STAY_ON"' EXIT
a shell svc power stayon usb
a shell input keyevent KEYCODE_WAKEUP
a shell wm dismiss-keyguard
sleep 2

echo "== $NAME: screen recording"
a shell am force-stop "$PKG"
a shell rm -f "/sdcard/$NAME.mp4"
a shell screenrecord --bit-rate 20000000 --time-limit 42 "/sdcard/$NAME.mp4" &
RECORDER=$!
sleep 2
a shell "$START" >/dev/null
wait "$RECORDER"
a pull "/sdcard/$NAME.mp4" "$OUT/$NAME.mp4" >/dev/null
a shell rm -f "/sdcard/$NAME.mp4"
a shell am force-stop "$PKG"
sleep 5

echo "== $NAME: Perfetto"
a shell am force-stop "$PKG"
a shell rm -f "/data/misc/perfetto-traces/$NAME.pftrace"
a shell perfetto --txt -c - -o "/data/misc/perfetto-traces/$NAME.pftrace" --background \
  < "$DIR/tools/android-trace.pbtxt" >/dev/null
sleep 1
a shell "$START" >/dev/null
sleep 30
while a shell pidof perfetto >/dev/null; do sleep 1; done
# After the trace, so that dumpsys does not add CPU load to the measured window.
a shell dumpsys meminfo "$PKG" > "$OUT/$NAME.meminfo.txt"
a pull "/data/misc/perfetto-traces/$NAME.pftrace" "$OUT/$NAME.pftrace" >/dev/null
a shell rm -f "/data/misc/perfetto-traces/$NAME.pftrace"
a shell am force-stop "$PKG"
a shell dumpsys thermalservice | grep -m1 "Thermal Status"
echo "== $NAME: done"
