"""HTML-Bericht (report.py) als PDF schreiben – mit Qt, ohne weitere Abhängigkeit."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import (QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter,
                           QTextDocument)

from .. import __version__

HEADER_COLOR = "#8B0000"


def write_pdf(html: str, path: Path, *, title: str, landscape: bool = False,
              header: str | None = None) -> Path:
    """header: Vermerk oben auf JEDER Seite (z. B. „STRENG VERTRAULICH“),
    dunkelrot. Ohne header druckt Qt das Dokument wie gewohnt."""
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
    if header:
        _print_with_header(doc, writer, header)
    else:
        doc.print_(writer)
    del writer                     # schließt die Datei
    _repair_info_dict(tmp)
    tmp.replace(path)
    return path


def _print_with_header(doc: QTextDocument, writer: QPdfWriter, header: str) -> None:
    """Seiten selbst umbrechen und auf jede Seite den Vermerk setzen."""
    painter = QPainter(writer)
    try:
        page = writer.pageLayout().paintRectPixels(writer.resolution())
        dpi = writer.resolution()
        head_h = int(dpi * 0.42)                      # ~ 10,7 mm für den Vermerk
        # Dokument in Bildschirmpunkten setzen, dann auf Druckerauflösung skalieren
        scale = dpi / 72.0
        body = QSizeF(page.width() / scale, (page.height() - head_h) / scale)
        doc.setPageSize(body)
        pages = max(1, doc.pageCount())
        font = QFont()
        font.setBold(True)
        font.setPointSizeF(11)
        for i in range(pages):
            if i:
                writer.newPage()
            painter.save()
            painter.setFont(font)
            painter.setPen(QColor(HEADER_COLOR))
            painter.drawText(QRectF(0, 0, page.width(), head_h * 0.8),
                             int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                             header)
            painter.setPen(QColor(HEADER_COLOR))
            painter.drawLine(QPointF(0, head_h * 0.82), QPointF(page.width(), head_h * 0.82))
            painter.translate(0, head_h)
            painter.scale(scale, scale)
            painter.translate(0, -i * body.height())
            doc.drawContents(painter, QRectF(0, i * body.height(), body.width(), body.height()))
            painter.restore()
    finally:
        painter.end()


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
