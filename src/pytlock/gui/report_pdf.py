"""HTML-Bericht (report.py) als PDF schreiben – mit Qt, ohne weitere Abhängigkeit."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

from .. import __version__


def write_pdf(html: str, path: Path, *, title: str, landscape: bool = False) -> Path:
    path = Path(path)
    tmp = path.with_name(path.name + ".part")
    writer = QPdfWriter(str(tmp))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageOrientation(QPageLayout.Orientation.Landscape if landscape
                              else QPageLayout.Orientation.Portrait)
    writer.setPageMargins(QMarginsF(16, 14, 16, 14), QPageLayout.Unit.Millimeter)
    writer.setTitle(title)
    writer.setCreator(f"pytlock {__version__}")
    doc = QTextDocument()
    doc.setHtml(html)
    doc.print_(writer)
    del writer                     # schließt die Datei
    _repair_info_dict(tmp)
    tmp.replace(path)
    return path


# Qt 6.8.0 schließt das Info-Wörterbuch nicht ab ("/Trapped /False\n2\n" statt
# ">>"). Strenge Betrachter (poppler: "Dictionary key must be a name object")
# beanstanden das. Ersatz mit gleicher Länge, damit die xref-Offsets stimmen.
_BROKEN = b"/Trapped /False\n2\nendobj"
_FIXED = b"/Trapped /False>>\nendobj"


def _repair_info_dict(path: Path) -> None:
    data = path.read_bytes()
    head = data[:4096]
    if _BROKEN in head:
        assert len(_BROKEN) == len(_FIXED)
        path.write_bytes(head.replace(_BROKEN, _FIXED, 1) + data[4096:])
