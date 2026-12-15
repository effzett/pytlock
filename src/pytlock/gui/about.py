"""Hilfe-Menü: Über pytlock, Lizenzen, Über Qt.

Die LGPL-3.0 verlangt einen gut sichtbaren Hinweis, dass Qt verwendet wird
und unter welcher Lizenz, dazu die Lizenztexte und die Bezugsquelle des
Qt-Quellcodes. Das steht hier, in THIRD_PARTY_LICENSES.txt (im Paket) und
in „Über Qt“.
"""
from __future__ import annotations

import sys
from pathlib import Path

import PySide6
from PySide6.QtCore import Qt, QUrl, qVersion
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox, QWidget

from .. import __version__, strings as S

REPO = "https://github.com/effzett/pytlock"


def pyside_version() -> str:
    return PySide6.__version__


def qt_source_url() -> str:
    """Release mit dem Quellcode genau dieser Qt/PySide6-Version."""
    return f"{REPO}/releases/tag/qt-src-{pyside_version()}"


def bundle_dir() -> Path | None:
    """Ordner mit den mitgelieferten Dateien im PyInstaller-Paket, sonst None."""
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if base else None


def license_location() -> tuple[str, str]:
    """(URL, Anzeigetext) der Lizenzliste: im Paket die Datei, sonst GitHub."""
    d = bundle_dir()
    if d is not None:
        for name in ("THIRD_PARTY_LICENSES.txt", "THIRD_PARTY.txt"):
            p = d / name
            if p.is_file():
                return QUrl.fromLocalFile(str(p)).toString(), name
    return f"{REPO}/blob/main/packaging/THIRD_PARTY.txt", "THIRD_PARTY.txt"


def about_html() -> str:
    lic_url, lic_name = license_location()
    return S.ABOUT_TEXT.format(
        version=__version__, repo=REPO, contact=S.APP_CONTACT, qt=qVersion(),
        pyside=pyside_version(), src_url=qt_source_url(),
        lic_url=lic_url, lic_name=lic_name)


def show_about(parent: QWidget) -> None:
    box = QMessageBox(parent)
    box.setWindowTitle(S.ABOUT_TITLE)
    box.setTextFormat(Qt.TextFormat.RichText)
    box.setText(about_html())
    icon = parent.windowIcon() if parent is not None else None
    if icon is not None and not icon.isNull():
        box.setIconPixmap(icon.pixmap(64, 64))
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    box.exec()


def open_licenses() -> bool:
    url, _ = license_location()
    return QDesktopServices.openUrl(QUrl(url))
