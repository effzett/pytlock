# PyInstaller-Spezifikation. Aufruf im Projektwurzelverzeichnis:
#   pyinstaller packaging/pytlock.spec --noconfirm
# Erwartet das tle-Binary unter vendor/tle/ (siehe README).
import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
VERSION = re.search(r'__version__\s*=\s*"([^"]+)"',
                    (ROOT / "src" / "pytlock" / "__init__.py").read_text()).group(1)
exe_name = "tle.exe" if sys.platform == "win32" else "tle"
tle_path = ROOT / "vendor" / "tle" / exe_name
if not tle_path.is_file():
    raise SystemExit(f"tle fehlt: {tle_path}")

ICONS = ROOT / "packaging" / "icons"
datas = [(str(ROOT / "src" / "pytlock" / "data" / "tsa"), "pytlock/data/tsa"),
         (str(ROOT / "src" / "pytlock" / "data" / "icon"), "pytlock/data/icon"),
         (str(ROOT / "src" / "pytlock" / "data" / "sfx"), "pytlock/data/sfx"),
         (str(ROOT / "LICENSE"), "."),
         (str(ROOT / "packaging" / "licenses" / "LGPL-3.0.txt"), "."),
         (str(ROOT / "packaging" / "licenses" / "GPL-3.0.txt"), ".")]
# Vollständige Lizenzliste: in der CI von packaging/collect_licenses.py erzeugt
# (THIRD_PARTY_LICENSES.txt im Projektwurzelverzeichnis); lokal ersatzweise die
# handgepflegte Übersicht.
_tpl = ROOT / "THIRD_PARTY_LICENSES.txt"
datas.append((str(_tpl if _tpl.is_file() else ROOT / "packaging" / "THIRD_PARTY.txt"), "."))
binaries = [(str(tle_path), "bin")]

excludes = ["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
            "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtCharts",
            "PySide6.QtDataVisualization", "PySide6.QtPdf", "tkinter"]

a = Analysis([str(ROOT / "packaging" / "launch_gui.py")], pathex=[str(ROOT / "src")],
             binaries=binaries, datas=datas, hiddenimports=[], excludes=excludes,
             noarchive=False)
# Qt-Teile entfernen, die pytlock nicht braucht. Wichtig: Qt Virtual Keyboard
# gibt es für Open-Source-Nutzer nur unter GPL-3.0; es darf nicht in das
# MIT-Programm mit LGPL-Qt. Qml/Quick/Pdf ziehen nur dieses Plugin bzw. das
# PDF-Bildformat-Plugin nach. packaging/check_qt_bundle.py prüft das Ergebnis.
_QT_DROP = ("virtualkeyboard", "qt6quick", "qt6qml", "qt6pdf", "qtquick", "qtqml",
            "qtpdf", "imageformats/libqpdf", "imageformats/qpdf")


def _keep(entry) -> bool:
    name = entry[0].replace("\\", "/").lower()
    return not any(k in name for k in _QT_DROP)


a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="pytlock", console=False,
          target_arch="arm64" if sys.platform == "darwin" else None, upx=False,
          icon=str(ICONS / "pytlock.ico") if sys.platform == "win32" else None)
# Windows: Fensterprogramme haben keine Konsole. Für die Kommandozeile gibt es
# deshalb zusätzlich pytlock-cli.exe (Konsolenprogramm, dieselben Dateien).
# macOS/Linux: pytlock selbst startet mit Argumenten die Kommandozeile.
extra = []
if sys.platform == "win32":
    extra.append(EXE(pyz, a.scripts, [], exclude_binaries=True, name="pytlock-cli",
                     console=True, upx=False, icon=str(ICONS / "pytlock.ico")))
coll = COLLECT(exe, *extra, a.binaries, a.datas, name="pytlock", upx=False)

if sys.platform == "darwin":
    app = BUNDLE(coll, name="pytlock.app", bundle_identifier="de.zenmeister.pytlock",
                 icon=str(ICONS / "pytlock.icns"),
                 info_plist={"NSHighResolutionCapable": True,
                             "CFBundleShortVersionString": VERSION,
                             "CFBundleVersion": VERSION})
