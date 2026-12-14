"""Reiter „Serie“ der Oberfläche."""
import json
import os
import threading
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QDate, QDateTime, QTime  # noqa: E402

from pytlock import series as ser  # noqa: E402
from pytlock.gui.app import MainWindow  # noqa: E402
from pytlock.gui.series_tab import COL_LABEL, COL_STATUS, infer_template  # noqa: E402
from test_gui import LATEST, TestSettings  # noqa: E402


def _files(tmp_path, n):
    d = tmp_path / "q"
    d.mkdir(exist_ok=True)
    out = []
    for i in range(1, n + 1):
        p = d / f"Lösung {i}.txt"
        p.write_text(f"Inhalt {i}")
        out.append(p)
    return out


def _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path):
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "cfg.json"))
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    w.confirm_quit = lambda: True      # ein Fehlschlag darf nicht am Dialog hängen
    return w, w.ser


def _future(t, days=3):
    d = datetime.now() + timedelta(days=days)
    t.first.setDateTime(QDateTime(QDate(d.year, d.month, d.day), QTime(8, 0)))


def _cell(t, row, col):
    return t.table.item(row, col).text()


def test_infer_template():
    assert infer_template(["Aufgabe 1", "Aufgabe 2", "Aufgabe 3"]) == "Aufgabe {n}"
    assert infer_template(["1. Woche", "2. Woche"]) == "{n}. Woche"
    assert infer_template(["A", "B"]) == ""
    assert infer_template(["Aufgabe 1", None]) == ""


def _name(t, name):
    """Seriendatei von Hand benennen (wie Tippen im Feld)."""
    t.file.setText(str(Path(t.outdir.text()) / (name + ".pytlock-serie")))
    t._file_edited()


def test_series_name_is_file_name(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    files = _files(tmp_path, 2)
    t.add_paths(files)
    assert Path(t.file.text()).name == "Serie.pytlock-serie"
    _name(t, "Teil 2")
    t.prefix.setText("fi26")                               # von Hand benannt: bleibt
    assert Path(t.file.text()).name == "Teil 2.pytlock-serie"
    s = t.build_series()
    assert s.name == "Teil 2"
    assert "name" not in s.to_json(s.path)


def test_add_files_template_and_suggestions(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    files = _files(tmp_path, 3)
    assert not t.go.isEnabled()
    t.label_tpl.setText("Aufgabe {n}")
    t._template_edited("Aufgabe {n}")
    t.add_paths(files + [files[0]])                       # doppelt wird ignoriert
    t.prefix.setText("Kurs C")                            # Seriendatei folgt dem Kennzeichen
    assert t.table.rowCount() == 3
    assert t.outdir.text() == str(files[0].parent)
    assert t.file.text() == str(files[0].parent / "kurs-c.pytlock-serie")
    assert [_cell(t, r, COL_LABEL) for r in range(3)] == ["Aufgabe 1", "Aufgabe 2", "Aufgabe 3"]
    # Zeile verschieben: Bezeichnungen folgen der Nummer
    t.table.selectRow(2)
    t._move(-1)
    assert t.items[1].source == files[2] and t.items[1].label == "Aufgabe 2"
    # einzeln ändern
    t.table.item(0, COL_LABEL).setText("Einführung")
    assert t.items[0].label == "Einführung"


def test_duplicate_dates_are_colored(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    t.add_paths(_files(tmp_path, 3))
    t.first.setDateTime(QDateTime(QDate(2027, 1, 12), QTime(8, 0)))
    t.items[2].pinned = datetime(2027, 1, 12, 8, 0)
    t.refresh()
    bg = [t.table.item(r, 0).background().color() for r in range(3)]
    assert bg[0] == bg[2] and bg[0].alpha() > 0
    from PySide6.QtCore import Qt
    assert t.table.item(1, 0).background().style() == Qt.BrushStyle.NoBrush   # keine Farbe
    assert "mehreren Dateien" in t.check_lbl.text()


def test_check_blocks_start(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    files = _files(tmp_path, 2)
    t.add_paths(files)
    t.first.setDateTime(QDateTime(QDate(2020, 1, 1), QTime(8, 0)))
    assert not t.go.isEnabled() and "Vergangenheit" in t.check_lbl.text()
    _future(t)
    assert t.go.isEnabled(), t.check_lbl.text()
    # vorhandene, nicht geladene Seriendatei wird nicht überschrieben
    Path(t.file.text()).write_text("{}")
    t.refresh()
    assert not t.go.isEnabled() and "gibt es schon" in t.check_lbl.text()


def test_run_series_in_gui_and_reload(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    files = _files(tmp_path, 3)
    t.label_tpl.setText("Aufgabe {n}")
    t._template_edited("Aufgabe {n}")
    t.add_paths(files)
    _name(t, "Kurs")
    _future(t)
    t.repeat.setCurrentIndex(ser.REPEATS.index("daily"))
    t.fmt_html.setChecked(True)
    files[1].unlink()                           # Nr. 2 fehlt -> Start gesperrt
    t.refresh()
    assert not t.go.isEnabled() and "Quelle nicht gefunden" in t.check_lbl.text()
    files[1].write_text("Inhalt 2")
    t.refresh()
    t.go.click()
    qtbot.waitUntil(lambda: t.worker is None and bool(t.result.toPlainText()), timeout=30000)
    assert "3 von 3 verschlüsselt" in t.result.toPlainText(), t.result.toPlainText()
    assert [_cell(t, r, COL_STATUS) for r in range(3)] == ["fertig"] * 3
    sfile = Path(t.file.text())
    data = json.loads(sfile.read_text(encoding="utf-8"))
    assert len(data["results"]) == 3 and data["output"]["format"] == "both"
    out = files[0].parent / data["results"][0]["outputs"][0]
    with zipfile.ZipFile(out) as z:
        assert json.loads(z.read("pytlock.json"))["label"] == "Aufgabe 1"
    assert "schon verschlüsselt" in t.check_lbl.text()

    # in einem neuen Fenster laden: alles wieder da, fertig markiert
    w2, t2 = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    assert t2.load(sfile)
    assert t2.build_series().name == "Kurs" and t2.label_tpl.text() == "Aufgabe {n}"
    assert t2.repeat.currentData() == "daily" and t2.fmt() == "both"
    assert [_cell(t2, r, COL_STATUS) for r in range(3)] == ["fertig"] * 3
    # Datei ergänzen und weiterführen: nur die neue wird verschlüsselt
    extra = files[0].parent / "Lösung 4.txt"
    extra.write_text("Inhalt 4")
    t2.add_paths([extra])
    assert t2.go.isEnabled(), t2.check_lbl.text()
    t2.go.click()
    qtbot.waitUntil(lambda: t2.worker is None and bool(t2.result.toPlainText()), timeout=30000)
    assert "1 von 4 verschlüsselt, 0 fehlgeschlagen, 3 übersprungen" in t2.result.toPlainText()
    assert len(json.loads(sfile.read_text(encoding="utf-8"))["results"]) == 4


def test_failed_item_shows_error_in_row(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    files = _files(tmp_path, 2)
    t.add_paths(files)
    _future(t)
    real = ser.core.encrypt_file

    def flaky(src, *a, **kw):
        if src == files[1]:
            raise ser.core.PytlockError("kaputt")
        return real(src, *a, **kw)
    monkeypatch.setattr(ser.core, "encrypt_file", flaky)
    t.go.click()
    qtbot.waitUntil(lambda: t.worker is None and bool(t.result.toPlainText()), timeout=30000)
    assert _cell(t, 0, COL_STATUS) == "fertig"
    assert _cell(t, 1, COL_STATUS) == "Fehler: kaputt"
    assert "1 fehlgeschlagen" in t.result.toPlainText()


def test_inputs_locked_while_running_and_cancel(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    t.add_paths(_files(tmp_path, 2))
    _future(t)
    release = threading.Event()

    def job(cancel, progress):
        t.row_progress.emit(1, "timestamp", 1, 2)
        while not cancel.is_set() and not release.is_set():
            release.wait(0.05)
        from pytlock.tle import Cancelled
        raise Cancelled()
    t.start_job(job)
    w.confirm_quit = lambda: True          # bei einem Fehlschlag nicht am Dialog hängen
    qtbot.waitUntil(lambda: _cell(t, 0, COL_STATUS).startswith("läuft"), timeout=3000)
    assert "Hole Zeitstempel 50 %" in _cell(t, 0, COL_STATUS)
    assert not t.prefix.isEnabled() and not t.remove_btn.isEnabled()
    w.inform = lambda text: None
    assert not w.change_language("en")
    t._cancel()
    qtbot.waitUntil(lambda: t.worker is None, timeout=5000)
    assert t.prefix.isEnabled() and t.result.toPlainText()
    assert not _cell(t, 0, COL_STATUS).startswith("läuft")


def test_language_switch_keeps_series(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    from pytlock import strings as S
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    t.add_paths(_files(tmp_path, 2))
    _name(t, "Kurs")
    t.items[1].label = "Spezial"
    t.refresh()
    try:
        w.change_language("en")
        t2 = w.ser
        assert t2 is not t and Path(t2.file.text()).name == "Kurs.pytlock-serie" and t2.table.rowCount() == 2
        assert t2.table.horizontalHeaderItem(1).text() == "Date"
        assert t2.items[1].label == "Spezial"
        assert _cell(t2, 0, COL_STATUS) == "open"
    finally:
        S.set_language("de")


def test_once_hides_interval_and_uses_one_date(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    w.show()
    t.add_paths(_files(tmp_path, 3))
    t.first.setDateTime(QDateTime(QDate(2027, 1, 12), QTime(8, 0)))
    t.repeat.setCurrentIndex(ser.REPEATS.index("once"))
    assert t.every.isHidden() and t.every_unit.isHidden()
    assert {_cell(t, r, 1) for r in range(3)} == {"Di 12.01.2027 08:00"}
    from PySide6.QtCore import Qt
    assert t.table.item(0, 0).background().style() == Qt.BrushStyle.NoBrush
    assert "mehreren Dateien" not in t.check_lbl.text()
    t.repeat.setCurrentIndex(ser.REPEATS.index("weekly"))
    assert not t.every.isHidden()


def test_pin_row_and_save(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    t.add_paths(_files(tmp_path, 3))
    t.repeat.setCurrentIndex(ser.REPEATS.index("weekly"))
    t.first.setDateTime(QDateTime(QDate(2027, 1, 12), QTime(8, 0)))
    assert t.pin_row(1, datetime(2027, 2, 3, 10, 30, 45))
    assert t.items[1].pinned == datetime(2027, 2, 3, 10, 30)
    assert _cell(t, 1, 1) == "Mi 03.02.2027 10:30  (fest)"
    assert _cell(t, 2, 1) == "Di 26.01.2027 08:00"            # Nr. 3 bleibt auf der Regel
    assert t.pin_row(1, None) and _cell(t, 1, 1) == "Di 19.01.2027 08:00"


def test_pin_refused_for_done_item(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    files = _files(tmp_path, 2)
    t.add_paths(files)
    _future(t)
    t.go.click()
    qtbot.waitUntil(lambda: t.worker is None and bool(t.result.toPlainText()), timeout=30000)
    told = []
    monkeypatch.setattr("pytlock.gui.series_tab.QMessageBox.information",
                        lambda *a: told.append(a[2]))
    before = t.items[0].pinned
    assert not t.pin_row(0, datetime(2030, 1, 1, 8, 0))
    assert t.items[0].pinned == before and "schon verschlüsselt" in told[0]


def test_export_ics_from_gui(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    assert not t.ics_btn.isEnabled()
    t.add_paths(_files(tmp_path, 2))
    t.label_tpl.setText("Aufgabe {n}")
    t._template_edited("Aufgabe {n}")
    assert t.ics_btn.isEnabled()
    out = tmp_path / "kal.ics"
    t.write_ics(out)
    text = out.read_text(encoding="utf-8")
    assert text.count("BEGIN:VEVENT") == 2 and "Aufgabe 2" in text and "Lösung" not in text
    assert "Kalender gespeichert" in t.result.toPlainText()


def test_series_file_button_is_save_as(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    from PySide6.QtWidgets import QPushButton
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    texts = [b.text() for b in t.findChildren(QPushButton)]
    assert "Speichern unter …" in texts and "Öffnen …" in texts


def test_series_list_pdf(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    assert not t.list_btn.isEnabled()
    t.add_paths(_files(tmp_path, 2))
    _name(t, "Kurs")
    assert t.list_btn.isEnabled()
    assert t.list_path(t.build_series()).name == "Kurs-liste.pdf"
    out = tmp_path / "liste.pdf"
    t.write_list(out)
    assert out.read_bytes().startswith(b"%PDF") and "Gespeichert" in t.result.toPlainText()


def test_series_prefix_and_start_number(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    files = _files(tmp_path, 2)
    t.add_paths(files)
    assert not t.start_no.isEnabled()                       # ohne Kennzeichen
    (files[0].parent / "fi-2026-07-20250101.pytlock").write_text("alt")
    t.prefix.setText("fi-2026")
    assert t.start_no.isEnabled() and t.start_no.value() == 8
    t.repeat.setCurrentIndex(ser.REPEATS.index("weekly"))
    t.first.setDateTime(QDateTime(QDate(2027, 1, 12), QTime(8, 0)))
    assert [_cell(t, r, 4) for r in range(2)] == ["fi-2026-08-20270112  (.pytlock und .tlock.html)",
                                                   "fi-2026-09-20270119  (.pytlock und .tlock.html)"]
    t.start_no.setValue(20)                                 # von Hand
    (files[0].parent / "fi-2026-30-20250101.pytlock").write_text("alt")
    t.outdir.setText(str(files[0].parent))                  # löst keine Neuberechnung mehr aus
    assert t.start_no.value() == 20
    ser_ = t.build_series()
    assert ser_.prefix == "fi-2026" and ser_.start == 20


def test_series_prefix_run_and_reload(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    files = _files(tmp_path, 2)
    t.add_paths(files)
    t.prefix.setText("ae")
    _future(t)
    t.go.click()
    qtbot.waitUntil(lambda: t.worker is None and bool(t.result.toPlainText()), timeout=30000)
    assert "2 von 2 verschlüsselt" in t.result.toPlainText()
    assert t.start_no.value() == 1                          # fest, springt nicht auf 3
    w2, t2 = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    assert t2.load(Path(t.file.text()))
    assert t2.prefix.text() == "ae" and t2.start_no.value() == 1
    assert [_cell(t2, r, 5) for r in range(2)] == ["fertig", "fertig"]


def test_series_with_password(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    from pytlock import core
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    files = _files(tmp_path, 2)
    t.add_paths(files)
    t.prefix.setText("fi-2026")
    _future(t)
    t.pw.enable.setChecked(True)
    t.refresh()
    assert not t.go.isEnabled() and "Kennwort fehlt" in t.check_lbl.text()
    t.pw.pw1.setText("geheim-2026")
    t.pw.pw2.setText("geheim-2026")
    t.refresh()
    assert t.go.isEnabled(), t.check_lbl.text()
    t.go.click()
    qtbot.waitUntil(lambda: t.worker is None and bool(t.result.toPlainText()), timeout=30000)
    assert "2 von 2 verschlüsselt" in t.result.toPlainText(), t.result.toPlainText()
    sfile = Path(t.file.text())
    data = json.loads(sfile.read_text(encoding="utf-8"))
    assert data["password"] == {"hint": "fi-2026"}
    assert "geheim-2026" not in sfile.read_text(encoding="utf-8")
    out = files[0].parent / data["results"][0]["outputs"][0]
    assert core.inspect(out).password_hint == "fi-2026"
    # Serienliste mit Kennwort: streng vertraulich auf jeder Seite
    t.pw.receipt.setChecked(True)
    lst = tmp_path / "liste.pdf"
    t.write_list(lst)
    from test_gui import _pdf_text
    txt = _pdf_text(lst)
    if txt is not None:                      # Windows-Runner: altes pdftotext liest nichts
        assert "geheim-2026" in txt and "STRENG VERTRAULICH" in txt
    # neu laden: Schutz und Hinweis da, Kennwort muss neu eingegeben werden
    w2, t2 = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    assert t2.load(sfile)
    assert t2.pw.enabled() and t2.pw.hint_text() == "fi-2026" and t2.pw.password() is None


def test_series_defaults_and_binding_date(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    assert t.repeat.currentData() == "daily"                # Standard: täglich
    t.add_paths(_files(tmp_path, 3))
    t.first.setDateTime(QDateTime(QDate(2027, 1, 12), QTime(8, 0)))
    assert t.when_big.text() == "Dienstag, 12.01.2027 · 08:00 Uhr"
    assert "drand-Runde" in t.when_small.text()
    assert "3 Termine, letzter: Do 14.01.2027 08:00" in t.when_small.text()
    t.fmt_html.setChecked(False)
    assert _cell(t, 0, 4).endswith("-20270112.pytlock")    # nur ein Format: voller Name


def test_template_and_individual_labels(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    t.add_paths(_files(tmp_path, 3))
    t.label_tpl.setText("Aufgabe {n}")
    t._template_edited("Aufgabe {n}")
    t.table.item(1, COL_LABEL).setText("Sonderaufgabe")
    t.table.item(0, COL_LABEL).setText("Einleitung")
    t.table.item(2, COL_LABEL).setText("Schluss")
    assert t.label_tpl.text() == "" and "einzeln vergeben" in t.label_tpl.placeholderText()
    t.confirm_overwrite_labels = lambda: False                # Nein: nichts überschrieben
    t.label_tpl.setText("X {n}")
    t._template_edited("X {n}")
    assert [it.label for it in t.items] == ["Einleitung", "Sonderaufgabe", "Schluss"]
    assert t.label_tpl.text() == ""
    t.confirm_overwrite_labels = lambda: True                 # Ja: Vorlage gilt wieder
    t.label_tpl.setText("X {n}")
    t._template_edited("X {n}")
    assert [it.label for it in t.items] == ["X 1", "X 2", "X 3"]


def test_series_label_in_name(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    t.add_paths(_files(tmp_path, 2))
    t.prefix.setText("fi-2026")
    t.fmt_html.setChecked(False)
    t.label_tpl.setText("Aufgabe {n}")
    t._template_edited("Aufgabe {n}")
    assert "aufgabe" not in _cell(t, 0, 4)
    t.label_in_name.setChecked(True)
    assert _cell(t, 0, 4).endswith("-aufgabe-1.pytlock")
    assert _cell(t, 1, 4).endswith("-aufgabe-2.pytlock")
    s = t.build_series()
    assert s.to_json(tmp_path / "x.pytlock-serie")["output"]["label_in_name"] is True


def test_new_series_keeps_prefix_and_password(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    files = _files(tmp_path, 2)
    t.add_paths(files)
    t.prefix.setText("fi-2026")
    _future(t)
    t.pw.enable.setChecked(True)
    t.pw.pw1.setText("jahrgang")
    t.pw.pw2.setText("jahrgang")
    t.label_tpl.setText("Aufgabe {n}")
    t._template_edited("Aufgabe {n}")
    t.refresh()
    t.go.click()
    qtbot.waitUntil(lambda: t.worker is None and bool(t.result.toPlainText()), timeout=30000)
    old_file = Path(t.file.text())
    old_text = old_file.read_text(encoding="utf-8")
    assert t.loaded_path == old_file and old_file.parent == files[0].parent
    # alles verschlüsselt: keine Rückfrage
    t.confirm_new_series = lambda n: pytest.fail("keine Rückfrage erwartet")
    assert t.new_series()
    assert t.items == [] and t.table.rowCount() == 0 and t.results == []
    assert t.outdir.text() == "" and t.file.text() == "" and t.loaded_path is None
    assert t.label_tpl.text() == ""
    assert t.prefix.text() == "fi-2026" and t.pw.password() == "jahrgang"
    assert old_file.read_text(encoding="utf-8") == old_text            # unverändert
    # neue Dateien in anderem Ordner: Ausgabeordner, Seriendatei und Nummer folgen
    other = tmp_path / "jahrgang2"
    other.mkdir()
    f = other / "neu.txt"
    f.write_text("x")
    t.add_paths([f])
    assert t.outdir.text() == str(other)
    assert Path(t.file.text()).parent == other and Path(t.file.text()) != old_file
    assert t.start_no.value() == 1                                     # neuer Ordner: ab 1
    # offene Einträge: Rückfrage, „Nein“ behält die Liste
    asked = []
    t.confirm_new_series = lambda n: asked.append(n) or False
    assert not t.new_series() and asked == [1] and len(t.items) == 1


def test_label_from_file_names(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    files = _files(tmp_path, 2)
    d = tmp_path / "Projekt B"
    d.mkdir()
    (d / "x.txt").write_text("x")
    t.add_paths(files + [d])
    t.name_as_label.setChecked(True)
    assert t.label_tpl.text() == "{name}"
    assert [it.label for it in t.items] == [f.stem for f in files] + ["Projekt B"]
    # neu hinzugefügte Dateien bekommen ihren Namen ebenfalls
    extra = tmp_path / "Zusatz.pdf"
    extra.write_text("x")
    t.add_paths([extra])
    assert t.items[-1].label == "Zusatz"
    # Kombination per Hand
    t.label_tpl.setText("Aufgabe {n}: {name}")
    t._template_edited("Aufgabe {n}: {name}")
    assert not t.name_as_label.isChecked()
    assert t.items[0].label == f"Aufgabe 1: {files[0].stem}"
    # Häkchen weg (Vorlage {name}): Bezeichnungen leer
    t.name_as_label.setChecked(True)
    t.name_as_label.setChecked(False)
    assert t.label_tpl.text() == "" and all(it.label is None for it in t.items)


def test_label_from_file_names_survives_reload(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    files = _files(tmp_path, 2)
    t.add_paths(files)
    t.name_as_label.setChecked(True)
    _future(t)
    s = t.build_series()
    s.save()
    w2, t2 = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    assert t2.load(s.path)
    assert t2.name_as_label.isChecked() and t2.label_tpl.text() == "{name}"


def test_series_password_watchdog_and_archive(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    st = t.settings
    st.archive_dir = str(tmp_path / "ablage")
    files = _files(tmp_path, 2)
    t.prefix.setText("fi-2026")
    t.add_paths(files)
    _future(t)
    # Seriendatei im Ablageordner, automatisch nummeriert
    assert Path(t.file.text()) == tmp_path / "ablage" / "fi-2026" / "fi-2026-serie-01.pytlock-serie"
    t.pw.enable.setChecked(True)
    t.pw.pw1.setText("geheim-26")
    t.pw.pw2.setText("geheim-26")
    t.pw.hint.setText("Jahrgang 2026")
    t.refresh()
    t.go.click()
    qtbot.waitUntil(lambda: t.worker is None and bool(t.result.toPlainText()), timeout=30000)
    assert "Prüfwert für „fi-2026“ angelegt" in t.result.toPlainText()
    assert Path(t.file.text()).is_file()
    # neue Serie, falsches Kennwort -> gesperrt
    assert t.new_series()
    other = tmp_path / "q2"
    other.mkdir()
    f = other / "neu.txt"
    f.write_text("x")
    t.add_paths([f])
    assert Path(t.file.text()).name == "fi-2026-serie-02.pytlock-serie"
    assert t.pw.hint_text() == "Jahrgang 2026"                  # Hinweis aus der Tabelle
    _future(t, days=5)
    t.pw.pw1.setText("geheim-27")
    t.pw.pw2.setText("geheim-27")
    t.refresh()
    t.go.click()
    assert "passt nicht zum Kennzeichen" in t.result.toPlainText() and t.worker is None
    # Schutz aus, obwohl Prüfwert da: Rückfrage, „Nein“ bricht ab
    t.pw.enable.setChecked(False)
    t.confirm_without_password = lambda prefix: False
    t.refresh()
    t.go.click()
    assert "Abgebrochen" in t.result.toPlainText() and t.worker is None


def test_settings_dialog(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    from pytlock import prefixes
    from pytlock.gui.settings_dialog import COL_HINT, COL_ON, SettingsDialog
    from PySide6.QtCore import Qt
    w, t = _window(qtbot, fake_tle, tsa, monkeypatch, tmp_path)
    st = t.settings
    prefixes.remember(st, "fi-2025", "alt", "Jahrgang 2025")
    prefixes.remember(st, "fi-2026", "neu", "Jahrgang 2026")
    dlg = SettingsDialog(st, w)
    qtbot.addWidget(dlg)
    assert dlg.table.rowCount() == 2
    dlg.archive.setText(str(tmp_path / "ablage"))
    dlg.table.item(1, COL_HINT).setText("Kurs 2026")
    dlg.table.item(1, COL_ON).setCheckState(Qt.CheckState.Unchecked)
    dlg.table.selectRow(0)
    dlg._remove()
    dlg.apply()
    data = json.loads((tmp_path / "cfg.json").read_text())
    assert list(data["prefixes"]) == ["fi-2026"]
    assert data["prefixes"]["fi-2026"]["hint"] == "Kurs 2026"
    assert data["prefixes"]["fi-2026"]["check_on"] is False
    assert data["archive_dir"] == str(tmp_path / "ablage")
    assert prefixes.problem(st, "fi-2026", "falsch") is None      # Prüfung aus
