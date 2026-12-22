#!/usr/bin/env bash
# Membangun "Virtual Launchpad Native.app" dari source SwiftUI. Jalankan dari mana saja:
#   ./mac-native/build.sh
# Hasil: /Applications/Virtual Launchpad Native.app
set -euo pipefail

cd "$(dirname "$0")"
ROOT="$(cd .. && pwd)"
APP="/Applications/Virtual Launchpad Native.app"

swift build -c release

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp .build/release/VirtualLaunchpad "$APP/Contents/MacOS/VirtualLaunchpad"
cp "$ROOT/mac/AppIcon.icns" "$APP/Contents/Resources/AppIcon.icns"

cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key><string>VirtualLaunchpad</string>
    <key>CFBundleIdentifier</key><string>com.khincc.virtuallaunchpad.native</string>
    <key>CFBundleName</key><string>Virtual Launchpad Native</string>
    <key>CFBundleDisplayName</key><string>Virtual Launchpad</string>
    <key>CFBundleIconFile</key><string>AppIcon</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleShortVersionString</key><string>1.0</string>
    <key>CFBundleVersion</key><string>1</string>
    <key>LSMinimumSystemVersion</key><string>13.0</string>
    <key>NSHighResolutionCapable</key><true/>
    <key>NSPrincipalClass</key><string>NSApplication</string>
</dict>
</plist>
PLIST

codesign --force --sign - "$APP" >/dev/null 2>&1 || true
echo "Selesai: $APP"
