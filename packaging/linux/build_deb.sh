#!/usr/bin/env bash
# Baut aus dem PyInstaller-onedir-Build (dist/pytlock/) ein Debian-Paket.
# Aufruf im Projektwurzelverzeichnis:
#   packaging/linux/build_deb.sh 0.1.4 pytlock_0.1.4_amd64.deb
#
# Layout im Paket:
#   /opt/pytlock/                       Programm (PyInstaller-Ordner inkl. bin/tle)
#   /usr/bin/pytlock                    Symlink auf /opt/pytlock/pytlock
#   /usr/share/applications/pytlock.desktop
#   /usr/share/doc/pytlock/             copyright, LIESMICH
set -euo pipefail

VERSION="$1"
OUT="$2"
SRC="dist/pytlock"
[ -x "$SRC/pytlock" ] || { echo "fehlt: $SRC/pytlock" >&2; exit 1; }

ROOT="$(mktemp -d)/pkg"
install -d "$ROOT/DEBIAN" "$ROOT/opt" "$ROOT/usr/bin" \
           "$ROOT/usr/share/applications" "$ROOT/usr/share/doc/pytlock"

cp -a "$SRC" "$ROOT/opt/pytlock"
ln -s /opt/pytlock/pytlock "$ROOT/usr/bin/pytlock"
install -m 644 packaging/linux/pytlock.desktop "$ROOT/usr/share/applications/"
for png in packaging/icons/hicolor/*.png; do
  n="$(basename "$png" .png)"
  install -D -m 644 "$png" "$ROOT/usr/share/icons/hicolor/$n/apps/pytlock.png"
done
install -D -m 644 packaging/icons/pytlock-tight.svg \
  "$ROOT/usr/share/icons/hicolor/scalable/apps/pytlock.svg"
install -m 644 packaging/LIESMICH-Linux.txt "$ROOT/usr/share/doc/pytlock/LIESMICH"
install -m 644 packaging/licenses/LGPL-3.0.txt packaging/licenses/GPL-3.0.txt \
  "$ROOT/usr/share/doc/pytlock/"
TPL=THIRD_PARTY_LICENSES.txt; [ -f "$TPL" ] || TPL=packaging/THIRD_PARTY.txt
install -m 644 "$TPL" "$ROOT/usr/share/doc/pytlock/THIRD_PARTY_LICENSES.txt"
{
  echo "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/"
  echo "Upstream-Name: pytlock"
  echo "Source: https://github.com/effzett/pytlock"
  echo
  echo "Files: *"
  echo "License: MIT"
  sed 's/^$/./; s/^/ /' LICENSE
  echo
  echo "Comment: Mitgelieferte Drittkomponenten (PySide6/Qt, Python, tle u. a.);"
  echo " vollständige Lizenztexte in /usr/share/doc/pytlock/THIRD_PARTY_LICENSES.txt,"
  echo " LGPL-3.0.txt und GPL-3.0.txt."
  echo " ."
  sed 's/^$/./; s/^/ /' packaging/THIRD_PARTY.txt
} > "$ROOT/usr/share/doc/pytlock/copyright"

# Rechte normalisieren (Bauumgebung kann abweichende umask haben)
find "$ROOT/opt/pytlock" -type d -exec chmod 755 {} +
find "$ROOT/opt/pytlock" -type f -exec chmod u+rw,go+r,go-w {} +
TLE_BIN="$(find "$ROOT/opt/pytlock" -path '*/bin/tle' -type f | head -1)"
[ -n "$TLE_BIN" ] || { echo "tle fehlt im Build" >&2; exit 1; }
chmod 755 "$ROOT/opt/pytlock/pytlock" "$TLE_BIN"

SIZE_KB="$(du -sk "$ROOT" | cut -f1)"

# Laufzeitabhängigkeiten der Qt-Plattform-Plugins (xcb/wayland), die PyInstaller
# nicht mitliefert. „t64“-Alternativen für Debian 13 / Ubuntu 24.04.
cat > "$ROOT/DEBIAN/control" <<EOF
Package: pytlock
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: amd64
Maintainer: fz@zenmeister.de
Installed-Size: ${SIZE_KB}
Depends: libc6 (>= 2.35), libglib2.0-0t64 | libglib2.0-0, libdbus-1-3, libfontconfig1,
 libfreetype6, libegl1, libgl1, libxkbcommon0, libxkbcommon-x11-0, libx11-xcb1,
 libxcb1, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1,
 libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-xfixes0,
 libxcb-xinerama0, libxcb-xkb1, libwayland-client0, libwayland-cursor0,
 libwayland-egl1
Homepage: https://github.com/effzett/pytlock
Description: Zeitgesperrte Dateiverschlüsselung (drand/tlock) mit RFC-3161-Zeitstempel
 pytlock verschlüsselt eine Datei so, dass sie erst ab einem gewählten
 Zeitpunkt entschlüsselt werden kann (Timelock über das drand-Netz quicknet).
 Die Einlieferungszeit wird per RFC-3161-Zeitstempel belegt. Die lokale
 Systemzeit spielt keine Rolle.
EOF

dpkg-deb --root-owner-group --build -Zxz "$ROOT" "$OUT"
dpkg-deb --info "$OUT"
ls -l "$OUT"
