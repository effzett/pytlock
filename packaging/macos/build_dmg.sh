#!/usr/bin/env bash
# Baut aus dist/pytlock.app ein DMG mit Verknüpfung auf /Applications.
# Aufruf im Projektwurzelverzeichnis nach dem PyInstaller-Build:
#   packaging/macos/build_dmg.sh 0.1.4 pytlock-macos-arm64.dmg
set -euo pipefail

VERSION="$1"
OUT="$2"
APP="dist/pytlock.app"
[ -d "$APP" ] || { echo "fehlt: $APP" >&2; exit 1; }

STAGE="$(mktemp -d)/pytlock"
mkdir -p "$STAGE"
ditto "$APP" "$STAGE/pytlock.app"            # erhält Symlinks und Signatur
ln -s /Applications "$STAGE/Programme"
cp packaging/LIESMICH-macOS.txt "$STAGE/"
# Lizenzen sichtbar im Disk-Image (zusätzlich im App-Bundle unter Resources)
mkdir "$STAGE/Lizenzen"
cp LICENSE packaging/licenses/LGPL-3.0.txt packaging/licenses/GPL-3.0.txt "$STAGE/Lizenzen/"
cp "$(test -f THIRD_PARTY_LICENSES.txt && echo THIRD_PARTY_LICENSES.txt || echo packaging/THIRD_PARTY.txt)" \
  "$STAGE/Lizenzen/THIRD_PARTY_LICENSES.txt"

rm -f "$OUT"
# hdiutil scheitert auf CI-Runnern gelegentlich mit „Resource busy“.
for i in 1 2 3 4 5; do
  if hdiutil create -volname "pytlock $VERSION" -srcfolder "$STAGE" \
       -fs HFS+ -format UDZO -imagekey zlib-level=9 -ov "$OUT"; then
    break
  fi
  echo "hdiutil fehlgeschlagen (Versuch $i), neuer Versuch …" >&2
  sleep 5
  [ "$i" = 5 ] && exit 1
done

hdiutil verify "$OUT"
ls -l "$OUT"
