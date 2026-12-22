#!/usr/bin/env bash
# Membangun "Virtual Launchpad.app" dan VirtualLaunchpad-Mac.dmg dari kode yang sama dengan versi Windows
# (server.py + license.py + halaman web, dibungkus pywebview).
# Jalankan dari folder project:
#   ./mac/build.sh
# Hasil: dist/Virtual Launchpad.app dan dist/VirtualLaunchpad-Mac.dmg
#
# Env: DEV_ID (default Developer ID taufiq sholikhin; kalau tidak ada di keychain -> tanda tangan ad-hoc),
#      NOTARY_PROFILE (profil notarytool, default KHINAPPS; kosongkan untuk melewati notarisasi).
set -euo pipefail

cd "$(dirname "$0")/.."
VERSION="${VERSION:-1.1.0}"
APP_NAME="Virtual Launchpad"
APP="dist/$APP_NAME.app"
DMG="dist/VirtualLaunchpad-Mac.dmg"
PY=./.venv/bin/python
DEV_ID="${DEV_ID:-Developer ID Application: taufiq sholikhin (MYQ2H766UX)}"
NOTARY_PROFILE="${NOTARY_PROFILE-KHINAPPS}"
ENT="$PWD/mac/entitlements.plist"
if security find-identity -v -p codesigning | grep -qF "$DEV_ID"; then
  SIGN_ARGS=(--codesign-identity "$DEV_ID" --osx-entitlements-file "$ENT")
else
  echo "Developer ID tidak ditemukan, memakai tanda tangan ad-hoc (tanpa notarisasi)."
  DEV_ID=""
  SIGN_ARGS=()
fi

# Password OBS diisi pengguna di aplikasi. Jangan sampai ikut dibundel ke DMG.
if ! grep -q 'password: ""' config.js; then
  echo "config.js berisi password OBS. Kosongkan dulu (password: \"\") sebelum build." >&2
  exit 1
fi

if [ ! -x "$PY" ]; then
  echo "==> Membuat virtual environment .venv"
  python3 -m venv .venv
fi
if ! "$PY" -c "import PyInstaller, rtmidi, webview" 2>/dev/null; then
  echo "==> Memasang PyInstaller, pywebview, dan python-rtmidi"
  "$PY" -m pip install --upgrade pip pyinstaller pywebview python-rtmidi
fi

echo "==> Membuat $APP"
rm -rf "$APP" "dist/$APP_NAME"
"$PY" -m PyInstaller --windowed --noconfirm --clean \
  --name "$APP_NAME" \
  --icon "$PWD/mac/AppIcon.icns" \
  --osx-bundle-identifier com.khincc.virtuallaunchpad \
  --paths . \
  --distpath dist \
  --workpath mac/build \
  --specpath mac/build \
  --hidden-import rtmidi \
  --hidden-import license \
  ${SIGN_ARGS[@]+"${SIGN_ARGS[@]}"} \
  --collect-all webview \
  --add-data "$PWD/index.html:." \
  --add-data "$PWD/styles.css:." \
  --add-data "$PWD/config.js:." \
  --add-data "$PWD/obs.js:." \
  --add-data "$PWD/app.js:." \
  --add-data "$PWD/sounds:sounds" \
  mac/launcher.py
rm -rf "dist/$APP_NAME"  # folder onedir sementara; yang dipakai hanya .app

# Versi aplikasi + izin jaringan lokal (HP membuka launchpad lewat Wi-Fi)
PLIST="$APP/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$VERSION" "$PLIST"
plutil -replace CFBundleVersion -string "$VERSION" "$PLIST"
plutil -replace LSMinimumSystemVersion -string "11.0" "$PLIST"
plutil -replace NSLocalNetworkUsageDescription \
  -string "Virtual Launchpad membuka launchpad untuk HP di Wi-Fi yang sama." "$PLIST"
# Info.plist diubah, jadi segel bundle ditandatangani ulang (isi di dalamnya sudah ditandatangani PyInstaller)
if [ -n "$DEV_ID" ]; then
  codesign --force --options runtime --timestamp --entitlements "$ENT" --sign "$DEV_ID" "$APP"
else
  codesign --force --deep --sign - "$APP"
fi
codesign --verify --deep --strict "$APP"

echo "==> Membuat $DMG"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
rm -f "$DMG"
hdiutil create -volname "$APP_NAME" -srcfolder "$STAGE" -fs HFS+ -format UDZO -ov "$DMG" >/dev/null

if [ -n "$DEV_ID" ]; then
  codesign --force --timestamp --sign "$DEV_ID" "$DMG"
  if [ -n "$NOTARY_PROFILE" ]; then
    echo "==> Notarisasi Apple (beberapa menit)"
    xcrun notarytool submit "$DMG" --keychain-profile "$NOTARY_PROFILE" --wait
    xcrun stapler staple "$DMG"
    spctl -a -t open --context context:primary-signature -v "$DMG"
  fi
fi

echo "Selesai:"
echo "  $APP"
echo "  $DMG ($(du -h "$DMG" | cut -f1))"
