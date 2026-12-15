"""Qt6-Oberfläche (PySide6)."""
from __future__ import annotations

import os
import sys
import threading
import traceback
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path
from typing import Callable

from PySide6.QtCore import (
    QDateTime, QLibraryInfo, QLocale, QObject, Qt, QThread, QTimer, QTranslator, Signal,
)
from PySide6.QtGui import QAction, QActionGroup, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDateTimeEdit, QGridLayout, QGroupBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QPlainTextEdit, QProgressBar, QPushButton,
    QMessageBox, QSizePolicy, QTabWidget, QVBoxLayout, QWidget,
)

from .. import __version__, archive, core, folder, naming, prefixes, sfx, strings as S
from ..cli import _local, decrypt_text, encrypt_details, format_info
from ..config import Settings
from ..drand import DrandError
from ..tle import Cancelled, TleError, TleNotFound
from ..tsa import TsaError

PHASES = {"encrypt": S.PH_ENCRYPT, "decrypt": S.PH_DECRYPT,
          "timestamp": S.PH_TIMESTAMP, "hash": S.PH_HASH, "extract": S.PH_EXTRACT}


def describe_error(exc: BaseException) -> str:
    if isinstance(exc, Cancelled):
        return S.MSG_CANCELLED
    if isinstance(exc, TleNotFound):
        return S.MSG_NO_TLE.format(detail=exc)
    if isinstance(exc, DrandError):
        return S.MSG_NO_NETWORK.format(detail=exc)
    if isinstance(exc, TsaError):
        return S.MSG_TSA.format(detail=exc)
    if isinstance(exc, core.TargetInPast):
        return S.MSG_TARGET_PAST + "\n\n" + str(exc)
    # Unerwarteter Fehler: Typ und Aufrufstelle mit ausgeben, damit er sich
    # ohne Konsole (PyInstaller, windowed) eingrenzen lässt.
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)[-12:])
    return S.MSG_ERROR.format(detail=f"{type(exc).__name__}: {exc}") + "\n\n" + tb


# Laufende Worker gehören keinem Fenster, sondern dieser Menge. So kann das
# Zerstören eines Fensters nie einen noch laufenden QThread mitreißen (Qt bricht
# sonst mit abort() ab). Entfernt wird ein Worker erst, wenn er beendet ist.
_RUNNING: set["Worker"] = set()


class _Reaper(QObject):
    """Räumt beendete Worker im Hauptthread ab (nie im Worker-Thread selbst,
    sonst würde das QThread-Objekt in seinem eigenen, noch endenden Thread
    freigegeben)."""

    def reap(self) -> None:
        for w in [w for w in _RUNNING if w.isFinished()]:
            w.wait()
            _RUNNING.discard(w)


_reaper: _Reaper | None = None


def _get_reaper() -> _Reaper:
    global _reaper
    if _reaper is None:
        _reaper = _Reaper()
    return _reaper


class Worker(QThread):
    progress = Signal(str, int, int)
    done = Signal(object)
    failed = Signal(object)

    def __init__(self, fn: Callable, parent: QObject | None = None):
        super().__init__(parent)
        self.fn = fn
        self.cancel = threading.Event()

    def run(self) -> None:
        try:
            res = self.fn(self.cancel, lambda ph, d, t: self.progress.emit(ph, d, t))
        except BaseException as exc:  # noqa: BLE001
            self.failed.emit(exc)
        else:
            self.done.emit(res)


PATH_MIN_WIDTH = 460


def _user_path(text: str) -> Path | None:
    """Pfad aus einem Eingabefeld. Leer -> None. Ein leeres Feld darf nie zu
    Path("") = "." (aktueller Ordner, bei der App oft "/") werden."""
    t = text.strip()
    return Path(t).expanduser() if t else None


def _decimal(x: float) -> str:
    """Eine Nachkommastelle, Dezimalzeichen passend zur Sprache."""
    s = f"{x:.1f}"
    return s.replace(".", ",") if S.current_language() == "de" else s


def _form() -> QFormLayout:
    """Formular, dessen Felder die volle Breite nutzen. Unter macOS bleiben
    Felder sonst auf ihrer Mindestgröße (FieldsStayAtSizeHint)."""
    form = QFormLayout()
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return form


def _path_edit(edit: QLineEdit) -> QLineEdit:
    edit.setMinimumWidth(PATH_MIN_WIDTH)
    edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return edit


class DropLineEdit(QLineEdit):
    def __init__(self, placeholder: str = ""):
        super().__init__()
        self.setPlaceholderText(placeholder)
        self.setAcceptDrops(True)
        _path_edit(self)

    def dragEnterEvent(self, e):  # noqa: N802
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):  # noqa: N802
        urls = e.mimeData().urls()
        if urls and urls[0].isLocalFile():
            self.setText(urls[0].toLocalFile())
            self.editingFinished.emit()


class OpPanel(QWidget):
    """Gemeinsamer Teil: Fortschritt, Abbrechen, Ergebnistext."""

    def __init__(self):
        super().__init__()
        self.worker: Worker | None = None
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        self.phase = QLabel()
        self.cancel_btn = QPushButton(S.BTN_CANCEL)
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self._cancel)
        self.result = QPlainTextEdit()
        self.result.setReadOnly(True)

    def progress_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(self.phase)
        row.addWidget(self.bar, 1)
        row.addWidget(self.cancel_btn)
        return row

    def start(self, fn, on_done, buttons: list[QPushButton]):
        self.result.clear()
        self.phase.setText(S.PH_CONNECT)
        self.bar.setRange(0, 0)
        self.bar.setVisible(True)
        self.cancel_btn.setVisible(True)
        for b in buttons:
            b.setEnabled(False)
        w = Worker(fn)   # bewusst ohne Eltern-Widget, siehe _RUNNING
        _RUNNING.add(w)
        w.finished.connect(_get_reaper().reap)
        self._buttons = buttons
        self._on_done = on_done
        # Ziel sind Methoden dieses Widgets: Wird es zerstört, trennt Qt die
        # Verbindungen selbst, ein später fertiger Worker greift ins Leere.
        w.progress.connect(self._on_progress)
        w.done.connect(self._worker_done)
        w.failed.connect(self._worker_failed)
        self.worker = w
        w.start()

    def _finish(self) -> None:
        self.bar.setVisible(False)
        self.cancel_btn.setVisible(False)
        self.phase.clear()
        for b in self._buttons:
            b.setEnabled(True)
        self.worker = None

    def _worker_done(self, r) -> None:
        self._finish()
        self._on_done(r)

    def _worker_failed(self, e) -> None:
        self._finish()
        self.on_failed(e)

    def on_failed(self, exc: BaseException) -> None:
        self.result.setPlainText(describe_error(exc))

    def busy(self) -> bool:
        return self.worker is not None and self.worker.isRunning()

    def stop(self, timeout_ms: int) -> bool:
        """Bricht einen laufenden Vorgang ab und wartet höchstens timeout_ms.
        True, wenn danach kein Thread mehr läuft."""
        w = self.worker
        if w is None:
            return True
        w.cancel.set()
        return w.wait(timeout_ms)

    def _on_progress(self, phase: str, done: int, total: int) -> None:
        self.phase.setText(PHASES.get(phase, phase))
        if total > 0:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(1000 * done / total))
        else:
            self.bar.setRange(0, 0)

    def _cancel(self):
        if self.worker:
            self.worker.cancel.set()


def password_watchdog(parent, settings, prefix: str | None, password: str | None) -> str | None:
    """Prüfwert je Kennzeichen: falsches Kennwort -> Fehlertext; Kennzeichen mit
    Kennwort, aber Schutz aus -> Rückfrage. None = weiter."""
    from PySide6.QtWidgets import QApplication
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        problem = prefixes.problem(settings, prefix, password)
    finally:
        QApplication.restoreOverrideCursor()
    if problem:
        return problem
    e = prefixes.entry(settings, prefix)
    if (not password and settings.bind_password and e and e.get("check")
            and e.get("check_on") is not False):
        if parent.confirm_without_password(prefix) is False:
            return S.PFX_CANCELLED
    return None


def confirm_private_place(parent, path: Path, near: list[Path]) -> bool:
    """Belege, Listen, Seriendateien: Warnung bei Container-/Quellordner oder Git.
    Nur mit eingestelltem Ablageordner – ohne ihn bleibt alles wie bisher."""
    if not parent.settings.archive_dir:
        return True
    reason = archive.risk(path, near)
    if reason is None:
        return True
    return QMessageBox.question(parent, S.APP_TITLE, reason + "\n\n" + S.ARC_ASK) == \
        QMessageBox.StandardButton.Yes


def _big_label() -> QLabel:
    lbl = QLabel()
    f = lbl.font()
    f.setPointSizeF(f.pointSizeF() * 1.6)
    f.setBold(True)
    lbl.setFont(f)
    return lbl


def binding_texts(target: datetime) -> tuple[str, str, bool]:
    """(groß, klein, vergangen) für einen Zielzeitpunkt. Verbindlich ist die
    erste drand-Runde zum Zeitpunkt oder danach (quicknet: alle 3 s);
    gerechnet ohne Netz, nur zur Anzeige."""
    from ..drand import QUICKNET
    rnd = QUICKNET.round_at(target)
    unlock = QUICKNET.round_time(rnd).astimezone()
    big = S.LBL_TARGET_BIG.format(weekday=S.WEEKDAYS_LONG[unlock.weekday()],
                                  date=unlock.strftime("%d.%m.%Y"), time=unlock.strftime("%H:%M"))
    past = target <= datetime.now(timezone.utc)
    utc = unlock.astimezone(timezone.utc)
    small = ((S.LBL_TARGET_PAST + " · " if past else "")
             + S.LBL_TARGET_UTC.format(round=rnd, utc=utc.strftime("%d.%m.%Y %H:%M:%S")))
    return big, small, past


def _big_datetime(edit) -> None:
    """Datums-/Zeitfeld gut lesbar: größere Schrift, genug Breite."""
    f = edit.font()
    f.setPointSizeF(f.pointSizeF() * 1.25)
    edit.setFont(f)
    edit.setMinimumWidth(edit.fontMetrics().horizontalAdvance("00.00.0000 00:00") + 70)


class EncryptTab(OpPanel):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.src = DropLineEdit(S.DROP_HINT)
        self.src.editingFinished.connect(self._suggest_output)
        self.src.editingFinished.connect(lambda: self._update_sfx_state(check_dirs=True))
        src_btn = QPushButton(S.BTN_CHOOSE_FILE)
        src_btn.clicked.connect(self._choose_src)
        dir_btn = QPushButton(S.BTN_CHOOSE_DIR)
        dir_btn.clicked.connect(self._choose_dir)

        self.when = QDateTimeEdit(QDateTime.currentDateTime().addDays(1))
        self.when.setCalendarPopup(True)
        self.when.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.when.dateTimeChanged.connect(self._update_utc)
        self.utc = QLabel()
        _big_datetime(self.when)
        # Verbindlicher Freigabezeitpunkt groß daneben (nur Anzeige)
        self.when_big = _big_label()
        self.utc.setStyleSheet("color: palette(mid);")

        self.out = _path_edit(QLineEdit())
        out_btn = QPushButton(S.BTN_CHOOSE)
        out_btn.clicked.connect(self._choose_out)
        self.label = QLineEdit()
        self.label.setPlaceholderText(S.LBL_LABEL_HINT)
        self.label.setToolTip(S.TIP_LABEL)
        self.label.textChanged.connect(lambda *_: self._label_changed())
        self.label_in_name = QCheckBox(S.CB_LABEL_IN_NAME)
        self.label_in_name.setToolTip(S.TIP_LABEL_IN_NAME)
        self.label_in_name.setChecked(bool(settings.label_in_name))
        self.label_in_name.toggled.connect(self._label_in_name_toggled)
        self.label.setMaxLength(200)
        # Kennzeichen: Ausgabename <kennzeichen>-<nr>-<datum>, Nummer fortlaufend
        self.prefix = QLineEdit(settings.prefix or "")
        self.prefix.setPlaceholderText(S.LBL_PREFIX_HINT)
        self.prefix.setToolTip(S.TIP_PREFIX)
        self.prefix.setMaxLength(40)
        self.prefix.textChanged.connect(lambda *_: self._suggest_output(force=False))
        # Kennwort als zweites Schloss (Hinweis vorbelegt mit dem Kennzeichen)
        from .password import PasswordBox
        self.pw = PasswordBox()
        self._sync_hint(self.prefix.text())
        self.prefix.textChanged.connect(self._sync_hint)
        self._last_password: str | None = None
        self._last_prefix: str | None = None
        # Was nach außen geht: kurze Zusammenfassung unter den Feldern
        self.public_lbl = QLabel()
        self.public_lbl.setWordWrap(True)
        self.public_lbl.setTextFormat(Qt.TextFormat.PlainText)
        self.public_lbl.setStyleSheet("color: palette(mid);")

        # Ausgabeformat: eine oder beide Dateien aus demselben Container
        self._fmt_busy = False
        self.fmt_pytlock = QCheckBox(S.RB_PYTLOCK)
        self.fmt_pytlock.setChecked(True)
        self.sfx = QCheckBox(S.RB_SFX)
        # Vorauswahl: beide Formate. Die HTML-Datei braucht beim Empfänger kein
        # Programm; bei zu großen Quellen fällt sie automatisch weg und kommt
        # zurück, sobald wieder eine passende Quelle gewählt ist.
        self.sfx.setChecked(True)
        self._sfx_wanted = True
        pytlock_info = QLabel(S.DESC_PYTLOCK)
        self.sfx_info = QLabel()
        self.also_lbl = QLabel()
        self.also_lbl.setVisible(False)
        for lbl in (pytlock_info, self.sfx_info, self.also_lbl):
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: palette(mid);")
        fmt_box = QGroupBox(S.GRP_FORMAT)
        g = QGridLayout(fmt_box)
        g.setColumnMinimumWidth(0, 22)
        g.setColumnStretch(1, 1)
        g.addWidget(self.fmt_pytlock, 0, 0, 1, 2)
        g.addWidget(pytlock_info, 1, 1)
        g.addWidget(self.sfx, 2, 0, 1, 2)
        g.addWidget(self.sfx_info, 3, 1)
        self.fmt_pytlock.toggled.connect(lambda on: self._format_changed(self.fmt_pytlock, on))
        self.sfx.toggled.connect(lambda on: self._format_changed(self.sfx, on))
        self.out.textChanged.connect(lambda *_: self._update_also())
        self.src.textChanged.connect(lambda *_: self._update_sfx_state())

        self.go = QPushButton(S.BTN_ENCRYPT)
        self.go.clicked.connect(self._run)
        self.last_result: core.EncryptResult | None = None
        self.receipt_btn = QPushButton(S.BTN_RECEIPT)
        self.receipt_btn.setToolTip(S.TIP_RECEIPT)
        self.receipt_btn.setEnabled(False)
        self.receipt_btn.clicked.connect(self._save_receipt)
        hint = QLabel(S.MSG_SOURCE_WARNING)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: palette(mid);")

        form = _form()
        r1 = QHBoxLayout(); r1.addWidget(self.src, 1); r1.addWidget(src_btn); r1.addWidget(dir_btn)
        form.addRow(S.LBL_SOURCE, r1)
        big = QVBoxLayout(); big.setSpacing(0)
        big.addWidget(self.when_big); big.addWidget(self.utc)
        r2 = QHBoxLayout(); r2.addWidget(self.when); r2.addSpacing(16); r2.addLayout(big, 1)
        form.addRow(S.LBL_TARGET, r2)
        form.addRow(fmt_box)
        r3 = QHBoxLayout(); r3.addWidget(self.out, 1); r3.addWidget(out_btn)
        form.addRow(S.LBL_PREFIX, self.prefix)
        form.addRow(S.LBL_OUTPUT, r3)
        form.addRow("", self.also_lbl)
        rl = QHBoxLayout(); rl.addWidget(self.label, 1); rl.addWidget(self.label_in_name)
        form.addRow(S.LBL_LABEL, rl)
        form.addRow("", self.pw)
        form.addRow("", self.public_lbl)
        for sig in (self.out.textChanged, self.label.textChanged, self.src.textChanged,
                    self.when.dateTimeChanged):
            sig.connect(lambda *_: self._update_public())
        self.pw.changed.connect(self._update_public)

        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(hint)
        go_row = QHBoxLayout()
        go_row.addWidget(self.go, 1)
        go_row.addWidget(self.receipt_btn)
        lay.addLayout(go_row)
        lay.addLayout(self.progress_row())
        lay.addWidget(self.result, 1)
        self._update_sfx_state()
        self._update_utc()
        self._update_public()

    def _sync_hint(self, text: str) -> None:
        pre = naming.normalize(text)
        self.pw.set_prefix(pre, prefixes.hint_for(self.settings, pre))

    def _label_changed(self) -> None:
        if self.label_in_name.isChecked():
            self._suggest_output(force=False)

    def _label_in_name_toggled(self, on: bool) -> None:
        self.settings.label_in_name = on
        try:
            Settings.save_value("label_in_name", on)
        except OSError:
            pass
        self._suggest_output(force=False)

    def _update_public(self) -> None:
        """Zeigt, was vor der Freigabe für jeden sichtbar ist – und was nicht."""
        out = _user_path(self.out.text())
        src = _user_path(self.src.text())
        if out is None:
            self.public_lbl.setText("")
            return
        names = [out.name] + ([core.html_sibling(out).name] if self.both() else [])
        shown = [S.PUB_FILE.format(name=" + ".join(names))]
        label = self.label.text().strip()
        shown.append(S.PUB_LABEL.format(label=label) if label else S.PUB_NO_LABEL)
        if self.pw.enabled():
            hint = self.pw.hint_text()
            shown.append(S.PUB_HINT.format(hint=hint) if hint else S.PUB_PW_NO_HINT)
        shown.append(S.PUB_TIME)
        if src is not None and src.is_file():
            shown.append(S.PUB_SIZE)
        hidden = S.PUB_HIDDEN.format(name=src.name) if src is not None and src.name else \
            S.PUB_HIDDEN_NONAME
        if self.pw.enabled():
            hidden += S.PUB_HIDDEN_PW
        self.public_lbl.setText(S.PUB_HEAD + " " + " · ".join(shown) + "\n" + hidden)

    def target(self) -> datetime:
        # Sekunden zeigt das Feld nicht an – also auch nicht verwenden
        return self.when.dateTime().toPython().replace(second=0, microsecond=0).astimezone()

    def _update_utc(self):
        big, small, past = binding_texts(self.target())
        self.when_big.setText(big)
        self.when_big.setStyleSheet("color: #d93025;" if past else "")
        self.utc.setText(small)
        self._suggest_output(force=False)

    def _choose_src(self):
        fn, _ = QFileDialog.getOpenFileName(self, S.LBL_SOURCE)
        if fn:
            self.src.setText(fn)
            self._suggest_output(force=True)

    def _choose_dir(self):
        d = QFileDialog.getExistingDirectory(self, S.LBL_SOURCE)
        if d:
            self.src.setText(d)
            self._suggest_output(force=True)
            self._update_sfx_state(check_dirs=True)

    def _suggest_output(self, force: bool = True):
        p = _user_path(self.src.text())
        if p is None or not p.is_absolute():
            return
        src = str(p)
        cur = self.out.text()
        if force or not cur or cur.endswith((".pytlock", sfx.SUFFIX)):
            prefix = naming.normalize(self.prefix.text())
            label = self.label.text() if self.label_in_name.isChecked() else None
            if prefix:
                name = naming.numbered_name(
                    prefix, naming.next_number(Path(src).parent, prefix), self.target(),
                    html=self.only_html(), label=label)
            else:
                name = core.default_output_name(self.target(), self.only_html(), label=label)
            # freier Name: zwei Dateien mit gleichem Zeitpunkt -> "… (1).pytlock";
            # bei beiden Formaten müssen beide Namen frei sein
            self.out.setText(str(core.unique_outputs(Path(src).with_name(name),
                                                     with_html=self.both())))

    # --- Format ---------------------------------------------------------------

    def both(self) -> bool:
        return self.fmt_pytlock.isChecked() and self.sfx.isChecked()

    def only_html(self) -> bool:
        return self.sfx.isChecked() and not self.fmt_pytlock.isChecked()

    def _format_changed(self, box: QCheckBox, on: bool) -> None:
        if self._fmt_busy:
            return
        self._fmt_busy = True
        try:
            if not self.fmt_pytlock.isChecked() and not self.sfx.isChecked():
                # mindestens ein Format; ist HTML gesperrt, bleibt pytlock
                (box if box.isEnabled() else self.fmt_pytlock).setChecked(True)
            if box is self.sfx:
                self._sfx_wanted = on
            if box is self.sfx and on:
                self._update_sfx_state(check_dirs=True)
            self._sync_output_suffix()
        finally:
            self._fmt_busy = False
        self._update_also()

    def _sync_output_suffix(self) -> None:
        cur = self.out.text().strip()
        want = sfx.SUFFIX if self.only_html() else ".pytlock"
        for suf in (sfx.SUFFIX, ".pytlock"):
            if cur.endswith(suf) and suf != want:
                self.out.setText(cur[: -len(suf)] + want)
                return

    def _update_also(self) -> None:
        out = _user_path(self.out.text())
        show = self.both() and out is not None
        self.also_lbl.setVisible(show)
        if show:
            self.also_lbl.setText(S.LBL_ALSO.format(path=core.html_sibling(out).name))

    def _update_sfx_state(self, check_dirs: bool = False):
        max_mb = sfx.MAX_SOURCE_SIZE // 1048576
        p = _user_path(self.src.text())
        size = 0
        if p is None or not p.is_absolute():
            pass   # nichts gewählt oder unvollständig: nichts durchzählen
        elif p.is_file():
            size = p.stat().st_size
        elif p.is_dir() and check_dirs:
            # Nur nach abgeschlossener Eingabe: beim Tippen kämen Ordner wie "/"
            # vorbei, deren Durchlauf ewig dauern würde.
            size = folder.quick_size(p, sfx.MAX_SOURCE_SIZE)
            if size > sfx.MAX_SOURCE_SIZE:
                self._lock_sfx()
                self.sfx_info.setText(S.LBL_SFX_TOO_BIG_DIR.format(max_mb=max_mb))
                return
        if size > sfx.MAX_SOURCE_SIZE:
            self._lock_sfx()
            self.sfx_info.setText(S.LBL_SFX_TOO_BIG.format(
                size_mb=_decimal(size / 1048576), max_mb=max_mb))
            return
        self.sfx.setEnabled(True)
        if self._sfx_wanted and not self.sfx.isChecked():
            busy, self._fmt_busy = self._fmt_busy, True     # automatisch wieder an
            try:
                self.sfx.setChecked(True)
                self._sync_output_suffix()
            finally:
                self._fmt_busy = busy
            self._update_also()
        self.sfx_info.setText(S.DESC_SFX.format(max_mb=max_mb))

    def _lock_sfx(self) -> None:
        """HTML nicht möglich (zu groß): pytlock-Datei bleibt bzw. wird gewählt."""
        busy, self._fmt_busy = self._fmt_busy, True
        try:
            self.fmt_pytlock.setChecked(True)
            self.sfx.setChecked(False)
            self.sfx.setEnabled(False)
            self._sync_output_suffix()
        finally:
            self._fmt_busy = busy
        self._update_also()

    def _choose_out(self):
        flt = S.FILTER_SFX if self.only_html() else S.FILTER_PYTLOCK
        fn, _ = QFileDialog.getSaveFileName(self, S.LBL_OUTPUT, self.out.text(), flt)
        if fn:
            self.out.setText(fn)

    def _run(self):
        src = _user_path(self.src.text())
        if not self.out.text().strip():
            self._suggest_output(force=True)      # Ausgabe leer: Vorschlag nehmen
        out = _user_path(self.out.text())
        problem = None
        if src is None:
            problem = S.E_NO_SOURCE
        elif not src.is_absolute():
            problem = S.E_NOT_ABSOLUTE.format(path=src)
        elif not (src.is_file() or src.is_dir()):
            problem = S.E_NOT_FOUND.format(path=src)
        elif out is None:
            problem = S.E_NO_OUTPUT
        elif not out.is_absolute():
            problem = S.E_NOT_ABSOLUTE.format(path=out)
        elif out.is_dir():
            problem = S.E_OUTPUT_IS_DIR.format(path=out)
        if problem is None:
            problem = self.pw.problem()
        if problem is None:
            problem = password_watchdog(self, self.settings, naming.normalize(self.prefix.text()),
                                        self.pw.password())
        if problem:
            self.result.setPlainText(S.MSG_ERROR.format(detail=problem))
            return
        html_copy = core.html_sibling(out) if self.both() else None
        existing = [p for p in (out, html_copy) if p is not None and p.exists()]
        overwrite = False
        if existing:
            shown = existing[0] if len(existing) == 1 else "\n".join(map(str, existing))
            if not self.confirm_overwrite(shown):
                return
            overwrite = True
        target = self.target()
        st = self.settings
        self_decrypting = self.only_html()
        label = self.label.text().strip() or None
        password = self.pw.password()
        hint = self.pw.hint_text()
        self._last_password = password
        self._last_prefix = naming.normalize(self.prefix.text()) or None

        def job(cancel, progress):
            return core.encrypt_file(src, out, target, drand=st.drand(), tle=st.tle(),
                                     tsas=st.tsas, post=st.post, anchors=st.anchors,
                                     progress=progress, cancel=cancel,
                                     self_decrypting=self_decrypting, overwrite=overwrite,
                                     html_copy=html_copy, label=label,
                                     notify=lambda msg: progress(msg, 0, 0),
                                     password=password, password_hint=hint)

        self.start(job, self._done, [self.go])

    def _done(self, res: core.EncryptResult):
        self.last_result = res
        self.receipt_btn.setEnabled(True)
        remembered = prefixes.remember(self.settings, self._last_prefix,
                                       self._last_password if res.password else None,
                                       res.password_hint)
        first = min(res.stamps, key=lambda s: s.info.gen_time)
        text = S.MSG_DONE_ENCRYPT.format(
            output=res.output, unlock=_local(res.unlock_time), round=res.round,
            submitted=_local(first.info.gen_time), tsa=first.tsa_name) + encrypt_details(res)
        if res.html_output:
            text += S.MSG_ALSO.format(path=res.html_output)
        if any(str(o).endswith(sfx.SUFFIX) for o in res.outputs):
            text += S.MSG_DONE_SFX
        if remembered:
            text += "\n" + S.PFX_REMEMBERED.format(prefix=self._last_prefix)
        self.result.setPlainText(text)
        # Ausgabefeld auf den nächsten freien Namen setzen (gewählter Name
        # bleibt, bekommt nur "(1)"), damit ein weiterer Lauf mit gleichem
        # Zeitpunkt nicht dieselbe Datei trifft
        prefix = naming.normalize(self.prefix.text())
        if prefix:
            # Kennzeichen merken (Vorschlag beim nächsten Start) und gleich die
            # nächste Nummer vorschlagen
            self.settings.prefix = self.prefix.text().strip()
            try:
                Settings.save_value("prefix", self.settings.prefix)
            except OSError:
                pass
            self._suggest_output(force=True)
            return
        out = _user_path(self.out.text())
        if out is not None and (out.exists() or (self.both() and core.html_sibling(out).exists())):
            self.out.setText(str(core.unique_outputs(out, with_html=self.both())))

    def _save_receipt(self) -> None:
        res = self.last_result
        if res is None:
            return
        from .. import report
        where = archive.folder(self.settings, self._last_prefix) or Path(res.output).parent
        suggestion = where / report.receipt_name(res.output)
        fn, _ = QFileDialog.getSaveFileName(self, S.BTN_RECEIPT, str(suggestion), "PDF (*.pdf)")
        if fn and confirm_private_place(self, Path(fn), [Path(res.output).parent,
                                                         Path(res.source or res.output).parent]):
            self.write_receipt(Path(fn))

    def write_receipt(self, path: Path) -> None:
        from .. import report
        from .report_pdf import write_pdf
        res = self.last_result
        secret = self._last_password if (res.password and self.pw.in_receipt()) else None
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            write_pdf(report.receipt_html(res, password=secret), path, title=S.RPT_RECEIPT_TITLE,
                      header=S.RPT_CONFIDENTIAL if secret else None)
        except OSError as exc:
            QMessageBox.warning(self, S.APP_TITLE, S.MSG_ERROR.format(detail=exc))
            return
        self.result.appendPlainText("\n" + S.RPT_SAVED.format(path=path))

    def confirm_overwrite(self, path: Path) -> bool:
        return QMessageBox.question(self, S.APP_TITLE, S.ASK_OVERWRITE.format(path=path)) == \
            QMessageBox.StandardButton.Yes

    def confirm_without_password(self, prefix: str) -> bool:
        return QMessageBox.question(self, S.APP_TITLE, S.PFX_ASK_NO_PW.format(prefix=prefix)) == \
            QMessageBox.StandardButton.Yes


class DecryptTab(OpPanel):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.info: core.ContainerInfo | None = None
        self.remaining = 0
        self.unlock_text = ""
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)

        self._inspected: tuple[str, float] | None = None
        self.src = DropLineEdit(S.DROP_HINT_CONTAINER)
        # editingFinished kommt auch, wenn das Feld nur den Fokus verliert, etwa
        # beim Beenden. Dann nicht erneut prüfen, sondern nur bei geänderter Datei.
        self.src.editingFinished.connect(lambda: self._inspect(force=False))
        src_btn = QPushButton(S.BTN_CHOOSE)
        src_btn.clicked.connect(self._choose_src)
        self.details = QLabel()
        self.details.setTextFormat(Qt.TextFormat.PlainText)   # Bezeichnung ist fremder Text
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.outdir = _path_edit(QLineEdit())
        out_btn = QPushButton(S.BTN_CHOOSE)
        out_btn.clicked.connect(self._choose_dir)
        self.go = QPushButton(S.BTN_DECRYPT)
        self.go.clicked.connect(lambda: self._run())
        self.go.setEnabled(False)

        form = _form()
        r1 = QHBoxLayout(); r1.addWidget(self.src, 1); r1.addWidget(src_btn)
        form.addRow(S.LBL_CONTAINER, r1)
        r2 = QHBoxLayout(); r2.addWidget(self.outdir, 1); r2.addWidget(out_btn)
        form.addRow(S.LBL_OUTDIR, r2)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.details)
        lay.addWidget(self.go)
        lay.addLayout(self.progress_row())
        lay.addWidget(self.result, 1)

    def _choose_src(self):
        fn, _ = QFileDialog.getOpenFileName(self, S.LBL_CONTAINER, "", S.FILTER_OPEN)
        if fn:
            self.src.setText(fn)
            self._inspect()

    def _choose_dir(self):
        d = QFileDialog.getExistingDirectory(self, S.LBL_OUTDIR, self.outdir.text())
        if d:
            self.outdir.setText(d)

    def _inspect(self, force: bool = True):
        p = _user_path(self.src.text())
        key = None
        if p is not None and p.is_absolute():     # leer oder relativ: nichts prüfen
            try:
                key = (str(p.resolve()), p.stat().st_mtime) if p.is_file() else None
            except (OSError, ValueError):
                key = None
        if not force:
            win = self.window()
            if self.busy() or getattr(win, "_closing", False) or not win.isVisible():
                return
            if key is not None and key == self._inspected:
                return
        self.timer.stop()
        self.go.setEnabled(False)
        if key is None:
            self._inspected = None
            return
        self._inspected = key
        if not self.outdir.text():
            self.outdir.setText(str(p.parent))

        def job(cancel, progress):
            return core.inspect(p, anchors=self.settings.anchors, progress=progress,
                                cancel=cancel)

        def done(info: core.ContainerInfo):
            self.info = info
            self.show_info(info)

        self.start(job, done, [self.go])

    def show_info(self, info: core.ContainerInfo) -> None:
        text = format_info(info)
        if info.stamp_errors:
            text += "\n" + "\n".join(info.stamp_errors)
        self.details.setText(text)
        self.go.setEnabled(True)

    def ask_password(self, hint: str | None, wrong: bool) -> str | None:
        from .password import ask_password
        return ask_password(self, hint, wrong)

    def _run(self, password: str | None = None):
        if not self.info:
            return
        path = self.info.path
        out = _user_path(self.outdir.text()) or path.parent
        problem = None
        if not out.is_absolute():
            problem = S.E_NOT_ABSOLUTE.format(path=out)
        elif not out.is_dir():
            problem = S.E_OUTDIR_MISSING.format(path=out)
        if problem:
            self.result.setPlainText(S.MSG_ERROR.format(detail=problem))
            return
        st = self.settings

        def job(cancel, progress):
            return core.decrypt_file(path, out, drand=st.drand(), tle=st.tle(),
                                     anchors=st.anchors, progress=progress, cancel=cancel,
                                     password=password)

        self.start(job, self._done, [self.go])

    def on_failed(self, exc):
        if isinstance(exc, (core.PasswordRequired, core.WrongPasswordError)):
            pw = self.ask_password(exc.hint, isinstance(exc, core.WrongPasswordError))
            if pw:
                self._run(password=pw)
            else:
                self.result.setPlainText(S.PW_CANCELLED)
            return
        if isinstance(exc, core.NotYet):
            self.remaining = exc.remaining_seconds
            self.unlock_text = _local(exc.unlock_time)
            self._tick(first=True)
            self.timer.start()
        else:
            super().on_failed(exc)

    def _tick(self, first: bool = False):
        # Nur Anzeige: Ausgangswert stammt vom drand-Netz, nicht von der lokalen Uhr.
        if not first:
            self.remaining = max(0, self.remaining - 1)
        self.result.setPlainText(S.MSG_NOT_YET.format(
            unlock=self.unlock_text, remaining=S.fmt_duration(self.remaining)))
        if self.remaining == 0:
            self.timer.stop()

    def _done(self, r: core.DecryptResult):
        self.result.setPlainText(decrypt_text(r))


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings | None = None):
        super().__init__()
        self.settings = settings or Settings.load()
        self._build_ui()
        self._build_settings_menu()
        self._build_language_menu()
        self._build_help_menu()
        self.resize(960, 600)
        self._closing = False
        self.light = QLabel()
        self.light.setFixedSize(12, 12)
        self.status_text = QLabel()
        self.statusBar().addWidget(self.light)
        self.statusBar().addWidget(self.status_text, 1)
        # Zeigt den tatsächlichen Thread-Zustand, nicht nur den der Anzeige.
        self.status_timer = QTimer(self)
        self.status_timer.setInterval(250)
        self.status_timer.timeout.connect(self.update_status)
        self.status_timer.start()
        self.update_status()

    def update_status(self) -> None:
        busy = [p for p in self.panels() if p.busy()]
        color = "#d93025" if busy else "#1e8e3e"   # rot: läuft, grün: bereit
        self.light.setStyleSheet(f"background-color: {color}; border-radius: 6px;")
        if busy:
            phase = busy[0].phase.text() or S.PH_CONNECT
            self.status_text.setText(S.STATUS_BUSY.format(phase=phase.rstrip(" …")))
        else:
            self.status_text.setText(S.STATUS_READY)

    def panels(self) -> list[OpPanel]:
        return [self.enc, self.dec, self.ser]

    # --- Sprache -------------------------------------------------------------

    def _build_ui(self) -> None:
        self.setWindowTitle(f"{S.APP_TITLE}  v{__version__}  ·  {S.APP_CONTACT}")
        self.tabs = QTabWidget()
        self.enc = EncryptTab(self.settings)
        self.dec = DecryptTab(self.settings)
        self.tabs.addTab(self.enc, S.TAB_ENCRYPT)
        self.tabs.addTab(self.dec, S.TAB_DECRYPT)
        from .series_tab import SeriesTab    # importiert Teile dieses Moduls
        self.ser = SeriesTab(self.settings)
        self.tabs.addTab(self.ser, S.TAB_SERIES)
        self.setCentralWidget(self.tabs)   # löscht eine vorherige Oberfläche

    def _build_settings_menu(self) -> None:
        menu = self.menuBar().addMenu(S.MENU_FILE)
        self.settings_menu = menu
        act = QAction(S.ACT_SETTINGS, self)
        act.setMenuRole(QAction.MenuRole.PreferencesRole)   # macOS: im Programm-Menü
        act.triggered.connect(self.open_settings)
        menu.addAction(act)
        self.settings_action = act

    def open_settings(self) -> bool:
        from .settings_dialog import SettingsDialog
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec() != SettingsDialog.DialogCode.Accepted:
            return False
        dlg.apply()
        self.enc._sync_hint(self.enc.prefix.text())
        self.ser._sync_hint(self.ser.prefix.text())
        self.ser._suggest_file()
        return True

    def _build_language_menu(self) -> None:
        # Menütitel zweisprachig, damit man ihn in jeder Sprache findet
        menu = self.menuBar().addMenu(S.MENU_LANGUAGE)
        self.lang_group = QActionGroup(self)
        self.lang_actions: dict[str, QAction] = {}
        for code, name in S.LANGUAGES.items():
            act = QAction(name, self, checkable=True)
            act.setChecked(code == S.current_language())
            act.triggered.connect(lambda _=False, c=code: self.change_language(c))
            self.lang_group.addAction(act)
            menu.addAction(act)
            self.lang_actions[code] = act

    def _build_help_menu(self) -> None:
        """Über pytlock (mit LGPL-Hinweis zu Qt), Lizenzliste, Über Qt. Auf macOS
        wandern „Über …“ ins Programm-Menü; die Lizenzliste bleibt unter Hilfe."""
        menu = self.menuBar().addMenu(S.MENU_HELP)
        self.help_menu = menu
        self.about_action = QAction(S.ACT_ABOUT, self)
        self.about_action.setMenuRole(QAction.MenuRole.AboutRole)
        self.about_action.triggered.connect(self.show_about)
        self.licenses_action = QAction(S.ACT_LICENSES, self)
        self.licenses_action.setMenuRole(QAction.MenuRole.NoRole)
        self.licenses_action.triggered.connect(self.show_licenses)
        self.about_qt_action = QAction(S.ACT_ABOUT_QT, self)
        self.about_qt_action.setMenuRole(QAction.MenuRole.AboutQtRole)
        self.about_qt_action.triggered.connect(lambda: QApplication.aboutQt())
        for act in (self.about_action, self.licenses_action, self.about_qt_action):
            menu.addAction(act)

    def show_about(self) -> None:
        from .about import show_about
        show_about(self)

    def show_licenses(self) -> bool:
        from .about import license_location, open_licenses
        if open_licenses():
            return True
        self.inform(S.MSG_LICENSES_NOT_OPENED.format(path=license_location()[0]))
        return False

    def inform(self, text: str) -> None:
        QMessageBox.information(self, S.APP_TITLE, text)

    def change_language(self, code: str) -> bool:
        """Schaltet die Sprache um und baut die Oberfläche neu auf. Eingaben
        bleiben erhalten. Während eines Vorgangs nicht möglich."""
        if code == S.current_language():
            return True
        if any(p.busy() for p in self.panels()):
            self.lang_actions[S.current_language()].setChecked(True)
            self.inform(S.MSG_LANGUAGE_BUSY)
            return False
        state = self._save_state()
        S.set_language(code)
        install_qt_translator(code)
        try:
            Settings.save_language(code)
        except OSError:
            pass   # Einstellung nicht schreibbar: gilt dann nur für diese Sitzung
        self.settings.language = code
        self._build_ui()
        self._restore_state(state)
        self.settings_menu.setTitle(S.MENU_FILE)
        self.settings_action.setText(S.ACT_SETTINGS)
        self.help_menu.setTitle(S.MENU_HELP)
        self.about_action.setText(S.ACT_ABOUT)
        self.licenses_action.setText(S.ACT_LICENSES)
        self.about_qt_action.setText(S.ACT_ABOUT_QT)
        self.lang_actions[code].setChecked(True)
        self.update_status()
        return True

    def _save_state(self) -> dict:
        e, d = self.enc, self.dec
        return {
            "tab": self.tabs.currentIndex(),
            "enc_src": e.src.text(), "enc_when": e.when.dateTime(), "enc_out": e.out.text(),
            "enc_sfx": e.sfx.isChecked(), "enc_pytlock": e.fmt_pytlock.isChecked(),
            "enc_label": e.label.text(), "enc_last": e.last_result,
            "enc_label_in_name": e.label_in_name.isChecked(),
            "enc_prefix": e.prefix.text(), "enc_pw": e.pw.state(),
            "enc_last_pw": e._last_password,
            "enc_result": e.result.toPlainText(),
            "dec_src": d.src.text(), "dec_outdir": d.outdir.text(),
            "dec_info": d.info, "dec_inspected": d._inspected,
            "ser": self.ser.get_state(),
        }

    def _restore_state(self, st: dict) -> None:
        e, d = self.enc, self.dec
        for w in (e.src, e.out, d.src, d.outdir):
            w.blockSignals(True)
        try:
            e.src.setText(st["enc_src"])
            e.when.setDateTime(st["enc_when"])
            e.out.setText(st["enc_out"])
            d.src.setText(st["dec_src"])
            d.outdir.setText(st["dec_outdir"])
        finally:
            for w in (e.src, e.out, d.src, d.outdir):
                w.blockSignals(False)
        e._update_sfx_state(check_dirs=True)
        if st["enc_sfx"] and e.sfx.isEnabled():
            e.sfx.setChecked(True)
        if not st["enc_pytlock"] and e.sfx.isChecked():
            e.fmt_pytlock.setChecked(False)
        e.out.setText(st["enc_out"])          # Formatwechsel kann die Endung ändern
        e.label_in_name.blockSignals(True)
        e.label_in_name.setChecked(st["enc_label_in_name"])
        e.label_in_name.blockSignals(False)
        e.label.setText(st["enc_label"])
        e.prefix.blockSignals(True)
        e.prefix.setText(st["enc_prefix"])
        e.prefix.blockSignals(False)
        e.pw.set_state(st["enc_pw"])
        e._last_password = st["enc_last_pw"]
        if st["enc_last"] is not None:
            e.last_result = st["enc_last"]
            e.receipt_btn.setEnabled(True)
            e.result.setPlainText(st["enc_result"])
        if st["dec_info"] is not None:
            d.info = st["dec_info"]
            d._inspected = st["dec_inspected"]
            d.show_info(d.info)
        self.ser.set_state(st["ser"])
        self.tabs.setCurrentIndex(st["tab"])

    def confirm_quit(self) -> bool:
        return QMessageBox.question(self, S.APP_TITLE, S.ASK_QUIT_RUNNING) == \
            QMessageBox.StandardButton.Yes

    def closeEvent(self, e):  # noqa: N802
        # Ein QThread darf nicht zerstört werden, solange er läuft (sonst bricht
        # Qt das Programm mit abort() ab). Deshalb erst abbrechen und warten.
        running = [p for p in self.panels() if p.busy()]
        if not running:
            e.accept()
            return
        if not self._closing and not self.confirm_quit():
            e.ignore()
            return
        self._closing = True
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            stopped = all([p.stop(10000) for p in running])
        finally:
            QApplication.restoreOverrideCursor()
        if stopped:
            e.accept()
            return
        # Hängt z. B. noch in einem Netz-Timeout: Fenster bleibt, bis er fertig ist.
        e.ignore()
        for p in running:
            if p.worker is not None:
                p.worker.finished.connect(self.close)
            p.result.setPlainText(S.MSG_QUIT_WAIT)


def _app_icon() -> QIcon:
    """Fenster-Icon aus den Paketdaten; fehlt es, bleibt das Standard-Icon."""
    try:
        data = (resources.files("pytlock") / "data" / "icon" / "pytlock.png").read_bytes()
    except (FileNotFoundError, OSError):
        return QIcon()
    pix = QPixmap()
    pix.loadFromData(data, "PNG")
    return QIcon(pix)


_qt_translator: QTranslator | None = None


def install_qt_translator(code: str) -> None:
    """Übersetzt Qts eigene Texte (Standardknöpfe, Dateidialoge ohne natives
    Aussehen). Fehlt die .qm-Datei, bleibt es bei Qts Englisch."""
    global _qt_translator
    app = QApplication.instance()
    if app is None:
        return
    if _qt_translator is not None:
        app.removeTranslator(_qt_translator)
        _qt_translator = None
    if code == "en":
        return
    tr = QTranslator(app)
    path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if tr.load(f"qtbase_{code}", path):
        app.installTranslator(tr)
        _qt_translator = tr


def _system_ui_language() -> str:
    langs = QLocale.system().uiLanguages()
    return langs[0] if langs else QLocale.system().name()


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("pytlock")
    app.setWindowIcon(_app_icon())
    settings = Settings.load()
    code = S.set_language(S.detect_language(settings.language, system=_system_ui_language()))
    install_qt_translator(code)
    w = MainWindow(settings)
    w.show()
    rc = app.exec()
    # Letzte Sicherung, falls die Anwendung ohne closeEvent endet: keinen
    # laufenden QThread zerstören.
    for p in w.panels():
        p.stop(30000)
    if any(p.busy() for p in w.panels()):
        os._exit(rc)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
