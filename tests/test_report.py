"""Einlieferungsbeleg und Serienliste."""
import hashlib
import os
from datetime import datetime, timedelta, timezone

import pytest

from conftest import FakeDrand
from pytlock import core, report
from pytlock import series as ser
from pytlock.drand import QUICKNET


def _encrypt(tmp_path, fake_tle, tsa, **kw):
    src = tmp_path / "Lösung 1 & Co.pdf"        # unter Windows sind < > in Namen verboten
    src.write_bytes(b"geheime Loesung\n")
    latest = QUICKNET.round_at(datetime.now(timezone.utc))
    fake_tle.set_latest(latest)
    res = core.encrypt_file(src, tmp_path / "k.pytlock", datetime.now(timezone.utc) + timedelta(days=3),
                            drand=FakeDrand(latest), tle=fake_tle, post=tsa.post,
                            anchors=tsa.anchors, **kw)
    return src, res


def test_result_carries_receipt_data(tmp_path, fake_tle, tsa):
    src, res = _encrypt(tmp_path, fake_tle, tsa, label="Aufgabe 1")
    assert res.name == src.name and res.source == src
    assert res.plain_sha256 == hashlib.sha256(src.read_bytes()).hexdigest()
    assert res.plain_size == src.stat().st_size and res.label == "Aufgabe 1"
    assert len(res.payload_sha256) == 64


def test_receipt_html(tmp_path, fake_tle, tsa):
    src, res = _encrypt(tmp_path, fake_tle, tsa, label="Aufgabe <b>1</b>",
                        html_copy=tmp_path / "k.tlock.html")
    h = report.receipt_html(res)
    assert "Nur für den Ersteller." in h
    assert "Lösung 1 &amp; Co.pdf" in h                                   # maskiert
    assert "Aufgabe &lt;b&gt;1&lt;/b&gt;" in h and "<b>1</b>" not in h
    assert res.plain_sha256 in h
    for o in res.outputs:                                                # Prüfsummen der Ausgaben
        assert o.name in h and report.file_sha256(o) in h
    assert str(res.round) in h and "über den Inhalt (gesalzen)" in h
    assert report.receipt_name(res.output) == "k-beleg.pdf"
    assert report.receipt_name(tmp_path / "x.tlock.html") == "x-beleg.pdf"


def test_series_html(tmp_path):
    d = tmp_path / "q"
    d.mkdir()
    srcs = []
    for i in (1, 2):
        p = d / f"L{i}.txt"
        p.write_text(str(i))
        srcs.append(p)
    s = ser.new(tmp_path / "Kurs & C", start=datetime(2027, 1, 12, 8), sources=srcs,
                label="Aufgabe {n}", fmt="both")
    s.items[1].pinned = datetime(2027, 1, 20, 10, 0)
    h = report.series_html(s)
    assert "Kurs &amp; C" in h and "Nur für den Ersteller." in h
    assert "Aufgabe 2" in h and "Mi 20.01.2027 10:00 (fest)" in h
    assert "-01-20270112.pytlock<br>" in h and "-01-20270112.tlock.html" in h
    assert h.count("<tr><td>") == 2


def test_report_in_english(tmp_path, fake_tle, tsa):
    from pytlock import strings as S
    S.set_language("en")
    _, res = _encrypt(tmp_path, fake_tle, tsa)
    h = report.receipt_html(res)
    assert "For the creator only." in h and "submission receipt" in h
    assert report.receipt_name(res.output) == "k-receipt.pdf"


# ---------------------------------------------------------------- PDF (Qt)

def test_repair_info_dict(tmp_path):
    pytest.importorskip("PySide6")
    from pytlock.gui.report_pdf import _BROKEN, _FIXED, _repair_info_dict
    p = tmp_path / "x.pdf"
    raw = b"%PDF-1.4\n1 0 obj\n<<\n/Title (x)\n" + _BROKEN + b"\nrest\n"
    p.write_bytes(raw)
    _repair_info_dict(p)
    fixed = p.read_bytes()
    assert len(fixed) == len(raw) and _FIXED in fixed and _BROKEN not in fixed
    p.write_bytes(b"%PDF-1.4\nheil\n")                      # heile Datei bleibt unverändert
    _repair_info_dict(p)
    assert p.read_bytes() == b"%PDF-1.4\nheil\n"


def test_write_pdf(qtbot, tmp_path, fake_tle, tsa):
    from pytlock.gui.report_pdf import _BROKEN, write_pdf
    _, res = _encrypt(tmp_path, fake_tle, tsa)
    out = write_pdf(report.receipt_html(res), tmp_path / "b.pdf", title="Beleg")
    data = out.read_bytes()
    assert data.startswith(b"%PDF") and _BROKEN not in data
    assert not (tmp_path / "b.pdf.part").exists()
