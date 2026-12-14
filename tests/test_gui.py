import os
from pathlib import Path
from datetime import timedelta

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QDateTime  # noqa: E402

from conftest import FakeDrand  # noqa: E402
from pytlock.config import Settings  # noqa: E402
from pytlock.drand import QUICKNET  # noqa: E402
from pytlock.gui.app import MainWindow  # noqa: E402

LATEST = 20_000_000


class TestSettings(Settings):
    __test__ = False

    def __init__(self, tle, tsa, latest):
        super().__init__(post=tsa.post, anchors=tsa.anchors)
        self._tle = tle
        self.latest = latest

    def drand(self):
        return FakeDrand(self.latest)

    def tle(self):
        return self._tle


def test_encrypt_then_decrypt_via_gui(qtbot, tmp_path, fake_tle, tsa):
    st = TestSettings(fake_tle, tsa, LATEST)
    w = MainWindow(st)
    qtbot.addWidget(w)
    src = tmp_path / "notiz.txt"
    src.write_text("Inhalt")
    target = QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1)

    w.enc.src.setText(str(src))
    w.enc.when.setDateTime(QDateTime.fromSecsSinceEpoch(int(target.timestamp())))
    w.enc._suggest_output(force=True)
    out = w.enc.out.text()
    assert out.endswith(".pytlock")
    w.enc.go.click()
    qtbot.waitUntil(lambda: w.enc.worker is None and bool(w.enc.result.toPlainText()), timeout=20000)
    assert "Fertig" in w.enc.result.toPlainText(), w.enc.result.toPlainText()

    # zu früh
    w.dec.src.setText(out)
    w.dec._inspect()
    qtbot.waitUntil(lambda: w.dec.go.isEnabled(), timeout=20000)
    assert "Eingeliefert" in w.dec.details.text()
    w.dec.go.click()
    qtbot.waitUntil(lambda: "Noch gesperrt" in w.dec.result.toPlainText(), timeout=20000)

    # Zielrunde erreicht
    st.latest = LATEST + 60
    fake_tle.set_latest(LATEST + 60)
    w.dec.timer.stop()
    w.dec.outdir.setText(str(tmp_path / "o"))
    (tmp_path / "o").mkdir()
    w.dec.go.click()
    qtbot.waitUntil(lambda: "Entschlüsselt" in w.dec.result.toPlainText(), timeout=20000)
    assert (tmp_path / "o" / "notiz.txt").read_text() == "Inhalt"


def test_self_decrypting_switch(qtbot, tmp_path, fake_tle, tsa):
    st = TestSettings(fake_tle, tsa, LATEST)
    w = MainWindow(st)
    qtbot.addWidget(w)
    src = tmp_path / "loesung.txt"
    src.write_text("42")
    target = QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1)
    w.enc.src.setText(str(src))
    w.enc.when.setDateTime(QDateTime.fromSecsSinceEpoch(int(target.timestamp())))
    w.enc._suggest_output(force=True)
    # Vorauswahl: beide Formate
    assert w.enc.both() and w.enc.out.text().endswith(".pytlock")
    assert w.enc.also_lbl.isVisibleTo(w) and ".tlock.html" in w.enc.also_lbl.text()
    w.enc.sfx.setChecked(False)                     # nur pytlock
    assert w.enc.out.text().endswith(".pytlock") and not w.enc.also_lbl.isVisibleTo(w)
    w.enc.sfx.setChecked(True)                      # wieder beide
    w.enc.fmt_pytlock.setChecked(False)             # nur HTML
    assert w.enc.out.text().endswith(".tlock.html") and not w.enc.also_lbl.isVisibleTo(w)
    w.enc.sfx.setChecked(False)                     # letztes Kästchen bleibt an
    assert w.enc.sfx.isChecked()
    w.enc.fmt_pytlock.setChecked(True)
    w.enc.sfx.setChecked(False)                     # nur pytlock
    assert w.enc.out.text().endswith(".pytlock")
    w.enc.sfx.setChecked(True)
    w.enc.fmt_pytlock.setChecked(False)             # wieder nur HTML
    out = w.enc.out.text()
    w.enc.go.click()
    qtbot.waitUntil(lambda: w.enc.worker is None and bool(w.enc.result.toPlainText()), timeout=20000)
    text = w.enc.result.toPlainText()
    assert "Browser" in text, text
    from pytlock import sfx
    assert sfx.is_sfx(out)
    assert w.enc.out.text().endswith(" (1).tlock.html")     # nächster freier Name

    # Die HTML-Datei lässt sich im Entschlüsseln-Reiter öffnen
    w.dec.src.setText(out)
    w.dec._inspect()
    qtbot.waitUntil(lambda: w.dec.worker is None and w.dec.go.isEnabled(), timeout=20000)
    assert "drand-Runde" in w.dec.details.text()


def test_self_decrypting_switch_locked_for_large_files(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    from pytlock import sfx
    monkeypatch.setattr(sfx, "MAX_SOURCE_SIZE", 100)
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    small = tmp_path / "klein.txt"
    small.write_bytes(b"x" * 50)
    big = tmp_path / "gross.bin"
    big.write_bytes(b"x" * 101)
    w.enc.src.setText(str(small))
    assert w.enc.sfx.isEnabled()
    w.enc.sfx.setChecked(True)
    assert "20 MB" in w.enc.sfx_info.text() or "MB" in w.enc.sfx_info.text()
    w.enc.src.setText(str(big))
    assert not w.enc.sfx.isEnabled() and not w.enc.sfx.isChecked()
    assert w.enc.fmt_pytlock.isChecked()
    assert "Nicht möglich" in w.enc.sfx_info.text()
    assert "pytlock-Datei" in w.enc.sfx_info.text()
    w.enc.src.setText(str(small))
    assert w.enc.sfx.isEnabled()


def test_encrypt_folder_via_gui(qtbot, tmp_path, fake_tle, tsa):
    st = TestSettings(fake_tle, tsa, LATEST)
    w = MainWindow(st)
    qtbot.addWidget(w)
    src = tmp_path / "Lösungen"
    (src / "Teil 1").mkdir(parents=True)
    (src / "Teil 1" / "a.txt").write_text("A")
    (src / "b.txt").write_text("B")
    target = QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1)
    w.enc.src.setText(str(src))
    w.enc.src.editingFinished.emit()
    w.enc.when.setDateTime(QDateTime.fromSecsSinceEpoch(int(target.timestamp())))
    w.enc._suggest_output(force=True)
    out = w.enc.out.text()
    assert out.endswith(".pytlock") and "Lösungen" not in out
    w.enc.go.click()
    qtbot.waitUntil(lambda: w.enc.worker is None and bool(w.enc.result.toPlainText()), timeout=20000)
    text = w.enc.result.toPlainText()
    assert "Fertig" in text and "Ordner „Lösungen“ mit 2 Dateien" in text, text

    st.latest = LATEST + 60
    fake_tle.set_latest(LATEST + 60)
    w.dec.src.setText(out)
    w.dec._inspect()
    qtbot.waitUntil(lambda: w.dec.go.isEnabled(), timeout=20000)
    (tmp_path / "o").mkdir()
    w.dec.outdir.setText(str(tmp_path / "o"))
    w.dec.go.click()
    qtbot.waitUntil(lambda: "Entschlüsselt" in w.dec.result.toPlainText(), timeout=20000)
    assert (tmp_path / "o" / "Lösungen" / "Teil 1" / "a.txt").read_text() == "A"
    assert "2 Dateien" in w.dec.result.toPlainText()


def test_self_decrypting_locked_for_large_folder(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    from pytlock import sfx
    monkeypatch.setattr(sfx, "MAX_SOURCE_SIZE", 100)
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    d = tmp_path / "Gross"
    d.mkdir()
    (d / "a.bin").write_bytes(b"x" * 80)
    (d / "b.bin").write_bytes(b"x" * 80)
    w.enc.src.setText(str(d))
    w.enc.src.editingFinished.emit()
    assert not w.enc.sfx.isEnabled()
    assert "Ordner" in w.enc.sfx_info.text()


def test_path_fields_use_available_width(qtbot, fake_tle, tsa):
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    for edit in (w.enc.src, w.enc.out):
        assert edit.width() >= 460
    w.resize(1400, 600)
    qtbot.waitUntil(lambda: w.enc.src.width() > 800, timeout=3000)


def _hanging_job(release):
    def job(cancel, progress):
        # wartet auf Abbruch (oder Freigabe), wie ein laufender Vorgang
        while not cancel.is_set() and not release.is_set():
            cancel.wait(0.05)
        if cancel.is_set():
            from pytlock.tle import Cancelled
            raise Cancelled()
        return None
    return job


def test_close_while_running_cancels_and_waits(qtbot, fake_tle, tsa):
    import threading
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    w.show()
    w.confirm_quit = lambda: True
    w.enc.start(_hanging_job(threading.Event()), lambda r: None, [w.enc.go])
    qtbot.waitUntil(lambda: w.enc.busy(), timeout=3000)
    assert w.close()
    assert not w.enc.busy()


def test_close_while_running_can_be_declined(qtbot, fake_tle, tsa):
    import threading
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    w.show()
    w.confirm_quit = lambda: False
    release = threading.Event()
    w.enc.start(_hanging_job(release), lambda r: None, [w.enc.go])
    qtbot.waitUntil(lambda: w.enc.busy(), timeout=3000)
    assert not w.close()
    assert w.enc.busy()
    release.set()
    qtbot.waitUntil(lambda: w.enc.worker is None, timeout=5000)
    assert w.close()


def test_status_light_follows_worker(qtbot, fake_tle, tsa):
    import threading
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    assert w.status_text.text() == "Bereit"
    assert "#1e8e3e" in w.light.styleSheet()
    release = threading.Event()
    w.dec.start(_hanging_job(release), lambda r: None, [w.dec.go])
    qtbot.waitUntil(lambda: w.status_text.text().startswith("Läuft"), timeout=3000)
    assert "#d93025" in w.light.styleSheet()
    release.set()
    qtbot.waitUntil(lambda: w.status_text.text() == "Bereit", timeout=5000)


def test_focus_loss_does_not_reinspect(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    """Beim Beenden verliert das Feld den Fokus (editingFinished). Das darf
    keine neue Prüfung starten – das war die Ursache des Absturzes in 0.3.0."""
    from pytlock import core
    calls = []
    real = core.inspect
    monkeypatch.setattr(core, "inspect", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    st = TestSettings(fake_tle, tsa, LATEST)
    w = MainWindow(st)
    qtbot.addWidget(w)
    w.show()
    src = tmp_path / "a.txt"
    src.write_text("x")
    target = QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1)
    from pytlock import core as c
    dst = tmp_path / "a.pytlock"
    c.encrypt_file(src, dst, target, drand=st.drand(), tle=fake_tle, post=tsa.post,
                   anchors=tsa.anchors)
    w.dec.src.setText(str(dst))
    w.dec.src.editingFinished.emit()
    qtbot.waitUntil(lambda: w.dec.go.isEnabled(), timeout=10000)
    assert len(calls) == 1
    w.dec.src.editingFinished.emit()          # nur Fokuswechsel, gleiche Datei
    assert len(calls) == 1 and not w.dec.busy()
    w.dec._inspect()                          # ausdrücklich (Auswählen …)
    qtbot.waitUntil(lambda: len(calls) == 2 and w.dec.worker is None, timeout=10000)


def test_destroying_window_with_running_worker_does_not_abort(qtbot, fake_tle, tsa):
    """Auch ohne closeEvent (Fenster wird direkt zerstört) darf ein laufender
    Worker das Programm nicht abbrechen."""
    import threading
    from pytlock.gui import app as guiapp
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    release = threading.Event()
    w.enc.start(_hanging_job(release), lambda r: None, [w.enc.go])
    worker = w.enc.worker
    qtbot.waitUntil(lambda: worker.isRunning(), timeout=3000)
    w.deleteLater()
    qtbot.wait(100)                      # Fenster ist weg, Worker läuft weiter
    assert worker in guiapp._RUNNING and worker.isRunning()
    release.set()
    assert worker.wait(5000)
    qtbot.waitUntil(lambda: worker not in guiapp._RUNNING, timeout=3000)


def test_language_switch_rebuilds_ui_and_keeps_input(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    import json
    from pytlock import strings as S
    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"relays": ["https://api.drand.sh/"]}), encoding="utf-8")
    monkeypatch.setenv("PYTLOCK_CONFIG", str(cfg))
    st = TestSettings(fake_tle, tsa, LATEST)
    w = MainWindow(st)
    qtbot.addWidget(w)
    try:
        src = tmp_path / "notiz.txt"
        src.write_text("x")
        w.enc.src.setText(str(src))
        when = QDateTime.fromSecsSinceEpoch(int((QUICKNET.round_time(LATEST + 50)).timestamp()))
        w.enc.when.setDateTime(when)
        w.enc._suggest_output(force=True)
        w.enc.sfx.setChecked(True)
        out = w.enc.out.text()
        w.tabs.setCurrentIndex(1)
        assert w.enc.go.text() == "Zeitgesperrt verschlüsseln"

        assert w.change_language("en")
        assert S.current_language() == "en"
        assert w.tabs.tabText(0) == "Encrypt" and w.tabs.tabText(1) == "Decrypt"
        assert w.enc.go.text() == "Encrypt with time lock"
        assert w.enc.src.text() == str(src)
        assert w.enc.when.dateTime() == when
        assert w.enc.sfx.isChecked() and w.enc.out.text() == out
        assert w.tabs.currentIndex() == 1
        assert w.status_text.text() == "Ready"
        assert w.lang_actions["en"].isChecked()
        assert json.loads(cfg.read_text())["language"] == "en"
        assert json.loads(cfg.read_text())["relays"] == ["https://api.drand.sh/"]

        assert w.change_language("de")
        assert w.enc.go.text() == "Zeitgesperrt verschlüsseln"
    finally:
        S.set_language("de")


def test_language_switch_keeps_inspected_container(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    from pytlock import core
    from pytlock import strings as S
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "cfg.json"))
    st = TestSettings(fake_tle, tsa, LATEST)
    w = MainWindow(st)
    qtbot.addWidget(w)
    w.show()
    try:
        src = tmp_path / "a.txt"
        src.write_text("x")
        dst = tmp_path / "a.pytlock"
        core.encrypt_file(src, dst, QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1),
                          drand=st.drand(), tle=fake_tle, post=tsa.post, anchors=tsa.anchors)
        w.dec.src.setText(str(dst))
        w.dec._inspect()
        qtbot.waitUntil(lambda: w.dec.go.isEnabled() and w.dec.worker is None, timeout=10000)
        assert "Eingeliefert" in w.dec.details.text()
        w.change_language("en")
        assert "Submitted" in w.dec.details.text()
        assert w.dec.go.isEnabled() and not w.dec.busy()      # keine neue Prüfung
    finally:
        S.set_language("de")


def test_language_switch_blocked_while_running(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    import threading
    from pytlock import strings as S
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "cfg.json"))
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    told = []
    w.inform = told.append
    release = threading.Event()
    w.enc.start(_hanging_job(release), lambda r: None, [w.enc.go])
    qtbot.waitUntil(lambda: w.enc.busy(), timeout=3000)
    assert not w.change_language("en")
    assert S.current_language() == "de" and told and w.lang_actions["de"].isChecked()
    release.set()
    qtbot.waitUntil(lambda: w.enc.worker is None, timeout=5000)


def test_qt_standard_texts_translated(qtbot, fake_tle, tsa):
    from PySide6.QtCore import QCoreApplication
    from pytlock.gui import app as guiapp
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    try:
        guiapp.install_qt_translator("de")
        assert guiapp._qt_translator is not None
        assert QCoreApplication.translate("QPlatformTheme", "Cancel") == "Abbrechen"
        guiapp.install_qt_translator("en")
        assert guiapp._qt_translator is None
        assert QCoreApplication.translate("QPlatformTheme", "Cancel") == "Cancel"
    finally:
        guiapp.install_qt_translator("en")


def _no_walk(monkeypatch):
    """Ein leeres Feld darf nie den aktuellen Ordner durchzählen."""
    from pytlock import folder

    def boom(*a, **k):
        raise AssertionError("quick_size darf hier nicht laufen")
    monkeypatch.setattr(folder, "quick_size", boom)


def test_empty_source_is_rejected_without_walking_cwd(qtbot, fake_tle, tsa, monkeypatch):
    from pytlock import core
    _no_walk(monkeypatch)
    called = []
    monkeypatch.setattr(core, "encrypt_file", lambda *a, **k: called.append(1))
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    w.enc.src.setText("   ")
    w.enc.src.editingFinished.emit()
    assert w.enc.sfx.isEnabled()                      # keine "zu groß"-Sperre
    w.enc.go.click()
    assert "Keine Datei und kein Ordner gewählt" in w.enc.result.toPlainText()
    assert not called and w.enc.worker is None


def test_relative_source_is_rejected(qtbot, fake_tle, tsa, monkeypatch):
    from pytlock import core
    _no_walk(monkeypatch)
    called = []
    monkeypatch.setattr(core, "encrypt_file", lambda *a, **k: called.append(1))
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    w.enc.src.setText(".")
    w.enc.src.editingFinished.emit()
    w.enc.out.setText("/tmp/x.pytlock")
    w.enc.go.click()
    assert "vollständigen Pfad" in w.enc.result.toPlainText()
    assert not called


def test_empty_output_gets_suggestion(qtbot, tmp_path, fake_tle, tsa):
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    src = tmp_path / "a.txt"
    src.write_text("x")
    target = QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1)
    w.enc.when.setDateTime(QDateTime.fromSecsSinceEpoch(int(target.timestamp())))
    w.enc.src.setText(str(src))
    w.enc.out.setText("")
    w.enc.go.click()
    qtbot.waitUntil(lambda: w.enc.worker is None and bool(w.enc.result.toPlainText()), timeout=20000)
    assert "Fertig" in w.enc.result.toPlainText(), w.enc.result.toPlainText()
    assert list(tmp_path.glob("pytlock-*.pytlock"))


def test_output_folder_is_rejected(qtbot, tmp_path, fake_tle, tsa):
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    src = tmp_path / "a.txt"
    src.write_text("x")
    w.enc.src.setText(str(src))
    w.enc.out.setText(str(tmp_path))
    w.enc.go.click()
    assert "ist ein Ordner" in w.enc.result.toPlainText()
    assert w.enc.worker is None


def test_decrypt_missing_target_folder(qtbot, tmp_path, fake_tle, tsa):
    from pytlock import core
    st = TestSettings(fake_tle, tsa, LATEST)
    w = MainWindow(st)
    qtbot.addWidget(w)
    w.show()
    src = tmp_path / "a.txt"
    src.write_text("x")
    dst = tmp_path / "a.pytlock"
    core.encrypt_file(src, dst, QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1),
                      drand=st.drand(), tle=fake_tle, post=tsa.post, anchors=tsa.anchors)
    w.dec.src.setText(str(dst))
    w.dec._inspect()
    qtbot.waitUntil(lambda: w.dec.go.isEnabled() and w.dec.worker is None, timeout=10000)
    w.dec.outdir.setText(str(tmp_path / "gibt-es-nicht"))
    w.dec.go.click()
    assert "Zielordner nicht gefunden" in w.dec.result.toPlainText()
    assert w.dec.worker is None


def test_same_time_twice_gets_free_name_and_asks_before_overwrite(qtbot, tmp_path, fake_tle, tsa):
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    target = QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1)
    w.enc.when.setDateTime(QDateTime.fromSecsSinceEpoch(int(target.timestamp())))
    asked = []
    w.enc.confirm_overwrite = lambda p: (asked.append(p), False)[1]
    w.enc.sfx.setChecked(False)          # hier nur die .pytlock-Namen prüfen
    outs = []
    for name in ("a.txt", "b.txt"):
        src = tmp_path / name
        src.write_text(name)
        w.enc.src.setText(str(src))
        w.enc._suggest_output(force=True)
        outs.append(w.enc.out.text())
        w.enc.go.click()
        qtbot.waitUntil(lambda: w.enc.worker is None and "Fertig" in w.enc.result.toPlainText(),
                        timeout=20000)
        w.enc.result.clear()
    assert outs[0] != outs[1] and outs[1].endswith(" (1).pytlock")
    assert not asked
    # ausdrücklich eine vorhandene Datei als Ausgabe: Nachfrage, bei Nein nichts
    w.enc.out.setText(outs[0])
    before = open(outs[0], "rb").read()
    w.enc.go.click()
    assert asked and asked[0] == type(asked[0])(outs[0])
    assert w.enc.worker is None and open(outs[0], "rb").read() == before


def test_both_formats_from_one_run(qtbot, tmp_path, fake_tle, tsa):
    import zipfile
    from pytlock import core, sfx
    st = TestSettings(fake_tle, tsa, LATEST)
    w = MainWindow(st)
    qtbot.addWidget(w)
    src = tmp_path / "loesung.txt"
    src.write_text("42")
    target = QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1)
    w.enc.when.setDateTime(QDateTime.fromSecsSinceEpoch(int(target.timestamp())))
    w.enc.src.setText(str(src))
    w.enc._suggest_output(force=True)
    w.enc.sfx.setChecked(True)
    out = Path(w.enc.out.text())
    html = core.html_sibling(out)
    w.enc.go.click()
    qtbot.waitUntil(lambda: w.enc.worker is None and bool(w.enc.result.toPlainText()), timeout=20000)
    text = w.enc.result.toPlainText()
    assert "Fertig" in text and str(html) in text, text
    assert out.is_file() and sfx.is_sfx(html)
    # derselbe Container: identische Zeitstempel
    a = core.inspect(out, anchors=tsa.anchors)
    b = core.inspect(html, anchors=tsa.anchors)
    assert a.meta == b.meta
    # nächster Lauf: beide Namen frei
    nxt = Path(w.enc.out.text())
    assert nxt.name.endswith(" (1).pytlock") and not core.html_sibling(nxt).exists()


def test_html_locked_keeps_pytlock_when_both(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    from pytlock import sfx
    monkeypatch.setattr(sfx, "MAX_SOURCE_SIZE", 100)
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    small = tmp_path / "k.txt"
    small.write_bytes(b"x")
    big = tmp_path / "g.bin"
    big.write_bytes(b"x" * 200)
    w.enc.src.setText(str(small))
    w.enc.sfx.setChecked(True)
    w.enc.fmt_pytlock.setChecked(False)              # nur HTML
    w.enc.src.setText(str(big))                      # zu groß
    assert w.enc.fmt_pytlock.isChecked() and not w.enc.sfx.isChecked()
    assert not w.enc.sfx.isEnabled()


def test_label_is_stored_and_shown_as_text(qtbot, tmp_path, fake_tle, tsa):
    from PySide6.QtCore import Qt
    st = TestSettings(fake_tle, tsa, LATEST)
    w = MainWindow(st)
    qtbot.addWidget(w)
    src = tmp_path / "a.txt"
    src.write_text("x")
    target = QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1)
    w.enc.src.setText(str(src))
    w.enc.when.setDateTime(QDateTime.fromSecsSinceEpoch(int(target.timestamp())))
    w.enc._suggest_output(force=True)
    w.enc.label.setText("  <i>Aufgabe 3</i>  ")
    out = w.enc.out.text()
    w.enc.go.click()
    qtbot.waitUntil(lambda: w.enc.worker is None and bool(w.enc.result.toPlainText()), timeout=20000)
    assert "Fertig" in w.enc.result.toPlainText(), w.enc.result.toPlainText()
    w.dec.src.setText(out)
    w.dec._inspect()
    qtbot.waitUntil(lambda: w.dec.go.isEnabled() and w.dec.worker is None, timeout=20000)
    assert "Bezeichnung: <i>Aufgabe 3</i>" in w.dec.details.text()
    assert w.dec.details.textFormat() == Qt.TextFormat.PlainText


def test_label_survives_language_switch(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    from pytlock import strings as S
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "cfg.json"))
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    w.enc.label.setText("Aufgabe 9")
    try:
        w.change_language("en")
        assert w.enc.label.text() == "Aufgabe 9"
    finally:
        S.set_language("de")


def test_html_comes_back_after_large_file(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    from pytlock import sfx
    monkeypatch.setattr(sfx, "MAX_SOURCE_SIZE", 100)
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    big, small = tmp_path / "gross.bin", tmp_path / "klein.txt"
    big.write_bytes(b"x" * 500)
    small.write_text("ok")
    assert w.enc.sfx.isChecked()
    w.enc.src.setText(str(big))
    w.enc._update_sfx_state()
    assert not w.enc.sfx.isChecked() and not w.enc.sfx.isEnabled() and w.enc.fmt_pytlock.isChecked()
    w.enc.src.setText(str(small))
    w.enc._update_sfx_state()
    assert w.enc.sfx.isChecked() and w.enc.both()             # automatisch wieder an
    # bewusst abgewählt bleibt abgewählt
    w.enc.sfx.setChecked(False)
    w.enc.src.setText(str(big)); w.enc._update_sfx_state()
    w.enc.src.setText(str(small)); w.enc._update_sfx_state()
    assert not w.enc.sfx.isChecked()


def test_receipt_button(qtbot, tmp_path, fake_tle, tsa):
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    assert not w.enc.receipt_btn.isEnabled()
    src = tmp_path / "a.txt"
    src.write_text("x")
    target = QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1)
    w.enc.src.setText(str(src))
    w.enc.when.setDateTime(QDateTime.fromSecsSinceEpoch(int(target.timestamp())))
    w.enc._suggest_output(force=True)
    w.enc.go.click()
    qtbot.waitUntil(lambda: w.enc.worker is None and "Fertig" in w.enc.result.toPlainText(),
                    timeout=20000)
    assert w.enc.receipt_btn.isEnabled() and w.enc.last_result.name == "a.txt"
    out = tmp_path / "beleg.pdf"
    w.enc.write_receipt(out)
    assert out.read_bytes().startswith(b"%PDF") and "Gespeichert" in w.enc.result.toPlainText()


def test_prefix_names_and_numbers(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    import json
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "cfg.json"))
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    w.enc.sfx.setChecked(False)
    (tmp_path / "fi-2026-04-20250101.pytlock").write_text("alt")      # schon vergeben
    src = tmp_path / "a.txt"
    src.write_text("x")
    target = QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1)
    w.enc.src.setText(str(src))
    w.enc.when.setDateTime(QDateTime.fromSecsSinceEpoch(int(target.timestamp())))
    w.enc._suggest_output(force=True)
    assert Path(w.enc.out.text()).name.startswith("pytlock-")           # ohne Kennzeichen wie bisher
    w.enc.prefix.setText("FI 2026")                                    # Vorschlag folgt sofort
    day = target.astimezone().strftime("%Y%m%d")
    assert Path(w.enc.out.text()).name == f"fi-2026-05-{day}.pytlock"
    w.enc.go.click()
    qtbot.waitUntil(lambda: w.enc.worker is None and "Fertig" in w.enc.result.toPlainText(),
                    timeout=20000)
    assert (tmp_path / f"fi-2026-05-{day}.pytlock").is_file()
    assert Path(w.enc.out.text()).name == f"fi-2026-06-{day}.pytlock"    # nächste Nummer
    assert json.loads((tmp_path / "cfg.json").read_text())["prefix"] == "FI 2026"
    w2 = MainWindow(TestSettings(fake_tle, tsa, LATEST))               # beim nächsten Start
    qtbot.addWidget(w2)
    assert w2.enc.prefix.text() == ""          # TestSettings liest die Datei nicht …
    from pytlock.config import Settings
    assert Settings.load().prefix == "FI 2026"  # … die echte Einstellung schon


def _pdf_text(path):
    """Text des PDFs per pdftotext; None, wenn das Werkzeug fehlt oder (wie das
    alte pdftotext auf den Windows-Runnern) aus Qt-PDFs keinen Text liest."""
    import shutil
    import subprocess
    if not shutil.which("pdftotext"):
        return None
    txt = subprocess.run(["pdftotext", str(path), "-"], capture_output=True,
                         text=True, encoding="utf-8", errors="replace").stdout
    return txt if txt.strip() else None


def test_password_encrypt_receipt_decrypt_via_gui(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    from pytlock import core
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "cfg.json"))
    st = TestSettings(fake_tle, tsa, LATEST)
    w = MainWindow(st)
    qtbot.addWidget(w)
    e = w.enc
    e.sfx.setChecked(False)
    src = tmp_path / "loesung.txt"
    src.write_text("42")
    target = QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1)
    e.src.setText(str(src))
    e.when.setDateTime(QDateTime.fromSecsSinceEpoch(int(target.timestamp())))
    e.prefix.setText("fi-2026")
    assert not e.pw.fields.isVisibleTo(e)
    e.pw.enable.setChecked(True)
    assert e.pw.fields.isVisibleTo(e) and e.pw.hint.text() == "fi-2026"   # vorbelegt
    e.pw.pw1.setText("Kurs-Geheim-26")
    e.pw.pw2.setText("anders")
    e.go.click()
    assert "stimmen nicht überein" in e.result.toPlainText() and e.worker is None
    e.pw.pw2.setText("Kurs-Geheim-26")
    e.go.click()
    qtbot.waitUntil(lambda: e.worker is None and "Fertig" in e.result.toPlainText(), timeout=20000)
    out = e.last_result.output
    info = core.inspect(out)
    assert info.password_required and info.password_hint == "fi-2026"

    # Beleg: ohne Häkchen kein Kennwort, mit Häkchen dunkelrot + Vermerk auf jeder Seite
    plain = tmp_path / "beleg.pdf"
    e.write_receipt(plain)
    t = _pdf_text(plain)
    if t is not None:
        assert "Kurs-Geheim-26" not in t and "mit Kennwort geschützt" in t
        assert "STRENG VERTRAULICH" not in t
    e.pw.receipt.setChecked(True)
    secret = tmp_path / "beleg-geheim.pdf"
    e.write_receipt(secret)
    assert secret.read_bytes().startswith(b"%PDF")
    t = _pdf_text(secret)
    if t is not None:
        assert "Kurs-Geheim-26" in t and t.count("STRENG VERTRAULICH") >= 2

    # Entschlüsseln: Abfrage, erst falsch, dann richtig
    st.latest = LATEST + 60
    fake_tle.set_latest(LATEST + 60)
    answers = iter(["falsch", "Kurs-Geheim-26"])
    asked = []

    def ask(hint, wrong):
        asked.append((hint, wrong))
        return next(answers)
    w.dec.ask_password = ask
    w.dec.src.setText(str(out))
    w.dec._inspect()
    qtbot.waitUntil(lambda: w.dec.go.isEnabled(), timeout=20000)
    assert "Kennwort: ja, Hinweis: fi-2026" in w.dec.details.text()
    (tmp_path / "o").mkdir()
    w.dec.outdir.setText(str(tmp_path / "o"))
    w.dec.go.click()
    qtbot.waitUntil(lambda: "Entschlüsselt" in w.dec.result.toPlainText(), timeout=20000)
    assert asked == [("fi-2026", False), ("fi-2026", True)]
    assert (tmp_path / "o" / "loesung.txt").read_text() == "42"


def test_password_prompt_cancelled(qtbot, tmp_path, fake_tle, tsa):
    from pytlock import core
    src = tmp_path / "a.txt"
    src.write_text("x")
    out = tmp_path / "a.pytlock"
    core.encrypt_file(src, out, QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1),
                      drand=FakeDrand(LATEST), tle=fake_tle, post=tsa.post,
                      anchors=tsa.anchors, password="pw")
    st = TestSettings(fake_tle, tsa, LATEST + 60)
    fake_tle.set_latest(LATEST + 60)
    w = MainWindow(st)
    qtbot.addWidget(w)
    w.dec.ask_password = lambda hint, wrong: None
    w.dec.src.setText(str(out))
    w.dec._inspect()
    qtbot.waitUntil(lambda: w.dec.go.isEnabled(), timeout=20000)
    w.dec.go.click()
    qtbot.waitUntil(lambda: "Kein Kennwort" in w.dec.result.toPlainText(), timeout=20000)
    assert not (tmp_path / "a.txt.part").exists()


def test_password_box_survives_language_switch(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    from pytlock import strings as S
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    w.enc.pw.enable.setChecked(True)
    w.enc.pw.pw1.setText("abc")
    w.enc.pw.pw2.setText("abc")
    w.enc.pw.hint.setText("Kurs B")
    try:
        assert w.change_language("en")
        assert w.enc.pw.enabled() and w.enc.pw.password() == "abc"
        assert w.enc.pw.hint_text() == "Kurs B"
    finally:
        S.set_language("de")


def test_public_summary_shows_what_is_visible(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "cfg.json"))
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    e = w.enc
    src = tmp_path / "loesung-3.pdf"
    src.write_text("x")
    e.src.setText(str(src))
    e.prefix.setText("fi-2026")
    e._suggest_output(force=True)
    e.label.setText("Aufgabe 3")
    t = e.public_lbl.text()
    assert Path(e.out.text()).name in t and "Bezeichnung „Aufgabe 3“" in t
    assert "Originalname „loesung-3.pdf“" in t and "Kennwort" not in t
    e.pw.enable.setChecked(True)
    t = e.public_lbl.text()
    assert "Kennwort-Hinweis „fi-2026“" in t and "nur mit Kennwort" in t
    e.label.setText("")
    assert "keine Bezeichnung" in e.public_lbl.text()


def test_label_in_file_name(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    import json
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "cfg.json"))
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    e = w.enc
    e.sfx.setChecked(False)
    src = tmp_path / "a.txt"
    src.write_text("x")
    e.src.setText(str(src))
    e.prefix.setText("fi-2026")
    e._suggest_output(force=True)
    e.label.setText("Aufgabe 3")
    assert "aufgabe" not in Path(e.out.text()).name
    e.label_in_name.setChecked(True)
    assert Path(e.out.text()).name.endswith("-aufgabe-3.pytlock")
    e.label.setText("Aufgabe 4")
    assert Path(e.out.text()).name.endswith("-aufgabe-4.pytlock")
    assert json.loads((tmp_path / "cfg.json").read_text())["label_in_name"] is True


def test_encrypt_password_watchdog(qtbot, tmp_path, fake_tle, tsa, monkeypatch):
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "cfg.json"))
    w = MainWindow(TestSettings(fake_tle, tsa, LATEST))
    qtbot.addWidget(w)
    e = w.enc
    e.sfx.setChecked(False)
    target = QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1)
    e.when.setDateTime(QDateTime.fromSecsSinceEpoch(int(target.timestamp())))

    def run(name, pw):
        src = tmp_path / name
        src.write_text("x")
        e.src.setText(str(src))
        e._suggest_output(force=True)
        e.pw.pw1.setText(pw)
        e.pw.pw2.setText(pw)
        e.go.click()
        qtbot.waitUntil(lambda: e.worker is None and bool(e.result.toPlainText()), timeout=20000)
        return e.result.toPlainText()

    e.prefix.setText("fi-2026")
    e.pw.enable.setChecked(True)
    e.pw.hint.setText("Jahrgang 2026")
    assert "Prüfwert für „fi-2026“ angelegt" in run("a.txt", "eins")
    e.prefix.setText("fi-2027")
    e.prefix.setText("fi-2026")
    assert e.pw.hint_text() == "Jahrgang 2026"
    assert "passt nicht zum Kennzeichen" in run("b.txt", "zwei")
    assert "Fertig" in run("c.txt", "eins")
    # Beleg landet im Ablageordner je Kennzeichen
    w.settings.archive_dir = str(tmp_path / "ablage")
    from pytlock import archive
    assert archive.folder(w.settings, e._last_prefix) == tmp_path / "ablage" / "fi-2026"
