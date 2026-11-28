#!/bin/bash
# Builds iosrec.swift into measurements/build/iOSScreenRecorder.app.
# The app records the screen of a USB-connected iPhone, the same way QuickTime Player does.
# macOS asks for Camera access the first time it runs. It is an app bundle (not a plain command)
# so that macOS can show that prompt.
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP="$DIR/build/iOSScreenRecorder.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS"
swiftc -O -o "$APP/Contents/MacOS/iosrec" "$DIR/tools/iosrec.swift"
cat > "$APP/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleIdentifier</key><string>local.bouncingballs.iosscreenrecorder</string>
  <key>CFBundleName</key><string>iOS Screen Recorder</string>
  <key>CFBundleExecutable</key><string>iosrec</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>NSCameraUsageDescription</key><string>Records the screen of the iPhone connected by USB, for the bouncing balls benchmark.</string>
</dict>
</plist>
EOF
codesign --force --deep -s - "$APP"
echo "Built $APP"
