#!/usr/bin/env python3
"""Prüft nach dem PyInstaller-Build, welche Qt-Module im Paket stecken.

Grund (LGPL-3.0): Den Quellcode der mitgelieferten Qt-Module stellt der
Workflow qt-sources.yml als Release qt-src-<Version> bereit. Dessen Modulliste
(QT_SOURCE_MODULES unten) muss alles abdecken, was im Paket liegt. Außerdem
darf kein nur unter GPL-3.0 stehendes Modul (z. B. Qt Virtual Keyboard) in das
MIT-lizenzierte Programm gelangen.

Aufruf im Projektwurzelverzeichnis nach PyInstaller:
    python packaging/check_qt_bundle.py dist
Endet mit Exit-Code 1, wenn ein unerwartetes Qt-Modul gefunden wird.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# Qt-Quellmodule, die qt-sources.yml herunterlädt (gleiche Liste dort pflegen)
QT_SOURCE_MODULES = ["qtbase", "qtsvg", "qtimageformats", "qtwayland", "qttranslations"]

# Bibliotheken (Qt6<Name>) und ihr Quellmodul
ALLOWED = {
    # qtbase
    "Core": "qtbase", "Gui": "qtbase", "Widgets": "qtbase", "Network": "qtbase",
    "OpenGL": "qtbase", "OpenGLWidgets": "qtbase", "DBus": "qtbase",
    "PrintSupport": "qtbase", "Concurrent": "qtbase", "Xml": "qtbase", "Sql": "qtbase",
    "XcbQpa": "qtbase", "EglFSDeviceIntegration": "qtbase",
    "EglFsKmsSupport": "qtbase", "EglFsKmsGbmSupport": "qtbase",
    # qtsvg
    "Svg": "qtsvg", "SvgWidgets": "qtsvg",
    # qtwayland
    "WaylandClient": "qtwayland", "WlShellIntegration": "qtwayland",
    "WaylandEglClientHwIntegration": "qtwayland",
}
assert set(ALLOWED.values()) <= set(QT_SOURCE_MODULES)

LIB = re.compile(r"^(?:lib)?Qt6([A-Za-z]+?)(?:\.so(?:\.\d+)*|\.dll|\.dylib)$")
FRAMEWORK = re.compile(r"^Qt([A-Za-z]+)\.framework$")
BINDING = re.compile(r"^Qt([A-Za-z]+)\.(?:abi3\.so|pyd)$")
FORBIDDEN = re.compile(r"virtualkeyboard", re.I)


def scan(root: Path) -> tuple[dict[str, set[str]], list[str]]:
    found: dict[str, set[str]] = {}
    forbidden: list[str] = []
    for p in root.rglob("*"):
        rel = p.relative_to(root).as_posix()
        if FORBIDDEN.search(p.name):
            forbidden.append(rel)
        for rx in (LIB, FRAMEWORK, BINDING):
            m = rx.match(p.name)
            if m:
                found.setdefault(m.group(1), set()).add(rel)
    return found, forbidden


def main(argv: list[str]) -> int:
    root = Path(argv[1] if len(argv) > 1 else "dist")
    if not root.is_dir():
        print(f"::error::Ordner fehlt: {root}")
        return 1
    found, forbidden = scan(root)
    unknown = {k: v for k, v in found.items() if k not in ALLOWED}
    print("Qt-Module im Paket:", ", ".join(f"{k} ({ALLOWED.get(k, '?')})"
                                          for k in sorted(found)))
    rc = 0
    if forbidden:
        print("::error::Nur-GPL-Bestandteil im Paket (Qt Virtual Keyboard): "
              + ", ".join(sorted(forbidden)[:10]))
        rc = 1
    if unknown:
        for k, files in sorted(unknown.items()):
            print(f"::error::Unerwartetes Qt-Modul {k}: {sorted(files)[0]}")
        print("Entweder in packaging/pytlock.spec ausschließen oder Lizenz prüfen und "
              "das Quellmodul hier sowie in .github/workflows/qt-sources.yml ergänzen.")
        rc = 1
    if not found:
        print("::error::Keine Qt-Bibliotheken gefunden – falscher Ordner?")
        rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
