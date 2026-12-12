import os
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
    assert w.enc.out.text().endswith(".pytlock")
    w.enc.sfx.setChecked(True)
    assert w.enc.out.text().endswith(".tlock.html")
    w.enc.fmt_pytlock.setChecked(True)
    assert w.enc.out.text().endswith(".pytlock")
    w.enc.sfx.setChecked(True)
    w.enc.go.click()
    qtbot.waitUntil(lambda: w.enc.worker is None and bool(w.enc.result.toPlainText()), timeout=20000)
    text = w.enc.result.toPlainText()
    assert "Browser" in text, text
    from pytlock import sfx
    assert sfx.is_sfx(w.enc.out.text())

    # Die HTML-Datei lässt sich im Entschlüsseln-Reiter öffnen
    w.dec.src.setText(w.enc.out.text())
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
