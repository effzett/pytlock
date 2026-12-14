"""Reiter „Serie“: mehrere Dateien auf regelmäßige Termine verschlüsseln.

Die Oberfläche ist das Modell: Aus den Eingaben entsteht bei jeder Änderung
eine Series (series.py), deren Plan die Tabelle zeigt. Verschlüsselt wird mit
series.run im Hintergrund; jede fertige Datei landet sofort in der Seriendatei.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QDate, QDateTime, QTime, Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDateTimeEdit, QDialog, QDialogButtonBox,
    QFileDialog, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from .. import naming
from .. import series as seriesmod
from .. import strings as S
from ..config import Settings
from .app import PHASES, OpPanel, _form, _path_edit, _user_path

# Hintergrund für gleiche Termine: halbtransparent, damit es auch im
# dunklen Modus lesbar bleibt.
GROUP_COLORS = ["#4f8ef7", "#f7a14f", "#4fc98e", "#c94fd1", "#e3cf3b", "#ef5b5b"]
COL_NR, COL_TIME, COL_FILE, COL_LABEL, COL_OUT, COL_STATUS = range(6)
NAME_TPL = "{name}"


def group_color(group: int) -> QColor:
    c = QColor(GROUP_COLORS[group % len(GROUP_COLORS)])
    c.setAlpha(70)
    return c


def infer_template(labels: list[str | None], sources: list[Path] | None = None) -> str:
    """„Aufgabe 1“, „Aufgabe 2“ … -> „Aufgabe {n}“; alle = Dateiname -> „{name}“;
    sonst leer."""
    if not labels or any(not x for x in labels):
        return ""
    if sources and len(sources) == len(labels) and all(
            lbl == seriesmod.expand_label(NAME_TPL, i, s)
            for i, (lbl, s) in enumerate(zip(labels, sources), 1)):
        return NAME_TPL
    first = labels[0]
    if "1" not in first:
        return ""
    for i in range(len(first)):
        if first.startswith("1", i):
            tpl = first[:i] + "{n}" + first[i + 1:]
            if all(lbl == tpl.replace("{n}", str(k)) for k, lbl in enumerate(labels, 1)):
                return tpl
    return ""


class FileTable(QTableWidget):
    """Tabelle, die Dateien und Ordner per Drag & Drop annimmt."""
    dropped = Signal(list)
    # Restbreite für die Textspalten: Ausgabe bekommt am meisten
    WEIGHTS = {COL_FILE: 2, COL_LABEL: 2, COL_OUT: 4}

    def __init__(self):
        super().__init__(0, 6)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)

    def fit_columns(self) -> None:
        """Feste Spalten nach Inhalt, der Rest anteilig auf Datei, Bezeichnung und
        Ausgabe (2 : 2 : 4). Zu lange Texte werden in der Mitte gekürzt; der
        Tooltip zeigt sie vollständig."""
        hh = self.horizontalHeader()
        fixed = sum(hh.sectionSize(c) for c in range(self.columnCount())
                    if c not in self.WEIGHTS)
        rest = max(0, self.viewport().width() - fixed)
        total = sum(self.WEIGHTS.values())
        for col, w in self.WEIGHTS.items():
            hh.resizeSection(col, max(60, rest * w // total))

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self.fit_columns()

    def dragEnterEvent(self, e):  # noqa: N802
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):  # noqa: N802
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):  # noqa: N802
        paths = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            e.acceptProposedAction()
            self.dropped.emit(paths)


def _outputs_text(outputs: list[Path]) -> str:
    """Ausgabe(n) eines Eintrags: bei beiden Formaten Name einmal, Endungen dahinter."""
    if len(outputs) == 2 and outputs[0].name.endswith(".pytlock"):
        base = outputs[0].name[: -len(".pytlock")]
        return f"{base}  ({S.SER_OUT_BOTH})"
    return " · ".join(o.name for o in outputs)


class SeriesTab(OpPanel):
    row_progress = Signal(int, str, int, int)    # Nr., Phase, erledigt, gesamt
    item_done = Signal(object)                   # series.Outcome

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.items: list[seriesmod.Item] = []
        self.results: list[seriesmod.Result] = []
        self.loaded_path: Path | None = None     # aus dieser Datei geladen
        self.file_auto = True                    # Seriendatei-Name folgt Kennzeichen/Ordner
        self.row_state: dict[int, str] = {}      # Nr. -> Statustext während des Laufs
        self.plan: list[seriesmod.PlanEntry] = []
        self._running: seriesmod.Series | None = None
        self._total = 0                          # offene Dateien im laufenden Lauf
        self._finished = 0
        self._building = False

        self.file = _path_edit(QLineEdit())
        self.file.textEdited.connect(self._file_edited)
        open_btn = QPushButton(S.BTN_OPEN)
        open_btn.clicked.connect(self._open)
        self.new_btn = QPushButton(S.BTN_NEW_SERIES)
        self.new_btn.setToolTip(S.TIP_NEW_SERIES)
        self.new_btn.clicked.connect(lambda: self.new_series())
        file_btn = QPushButton(S.BTN_SAVE_AS)
        file_btn.setToolTip(S.TIP_SAVE_AS)
        file_btn.clicked.connect(self._choose_file)

        # Kennzeichen + Startnummer: Namen <kennzeichen>-<nr>-<datum>
        self.prefix = QLineEdit(settings.prefix or "")
        self.prefix.setPlaceholderText(S.LBL_PREFIX_HINT)
        self.prefix.setToolTip(S.TIP_PREFIX + "\n\n" + S.TIP_PREFIX_SERIES)
        self.prefix.setMaxLength(40)
        from .password import PasswordBox
        self.pw = PasswordBox()
        self._sync_hint(self.prefix.text())
        self.prefix.textChanged.connect(self._sync_hint)
        self.pw.changed.connect(self._changed)
        self.prefix.textChanged.connect(self._prefix_changed)
        self.start_no = QSpinBox()
        self.start_no.setRange(1, 99999)
        self.start_no.valueChanged.connect(self._start_changed)
        self.start_auto = True               # folgt der nächsten freien Nummer
        self.start_lbl = QLabel(S.SER_LBL_START_NO)

        self.first = QDateTimeEdit(QDateTime.currentDateTime().addDays(7))
        self.first.setCalendarPopup(True)
        self.first.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.first.setTime(QTime(self.first.time().hour(), 0))
        from .app import _big_datetime
        _big_datetime(self.first)
        self.first.dateTimeChanged.connect(self._changed)
        self.repeat = QComboBox()
        for key in seriesmod.REPEATS:
            self.repeat.addItem(S.REPEAT_NAMES[key], key)
        self.repeat.setCurrentIndex(seriesmod.REPEATS.index("daily"))
        self.repeat.currentIndexChanged.connect(self._repeat_changed)
        self.every = QSpinBox()
        self.every.setRange(1, 99)
        self.every.valueChanged.connect(self._changed)
        self.every_unit = QLabel()
        self.every_lbl = QLabel(S.SER_LBL_EVERY)
        # verbindlicher erster Termin groß daneben (wie im Verschlüsseln-Reiter)
        from .app import _big_label
        self.when_big = _big_label()
        self.when_small = QLabel()
        self.when_small.setStyleSheet("color: palette(mid);")

        self.label_tpl = QLineEdit()
        self.label_tpl.setPlaceholderText(S.SER_LABEL_HINT)
        self.label_tpl.setToolTip(S.TIP_LABEL + "\n\n" + S.TIP_LABEL_SERIES)
        self._labels_custom = False          # Zeilen einzeln geändert -> Vorlage gilt nicht mehr
        self.label_in_name = QCheckBox(S.CB_LABEL_IN_NAME)
        self.label_in_name.setToolTip(S.TIP_LABEL_IN_NAME)
        self.label_in_name.setChecked(bool(settings.label_in_name))
        self.label_in_name.toggled.connect(self._changed)
        # Bezeichnung = Dateiname (Vorlage {name}); öffentlich!
        self.name_as_label = QCheckBox(S.CB_NAME_AS_LABEL)
        self.name_as_label.setToolTip(S.TIP_NAME_AS_LABEL)
        self.name_as_label.toggled.connect(self._name_as_label_toggled)
        self.label_tpl.setMaxLength(200)
        self.label_tpl.textEdited.connect(self._template_edited)

        self.fmt_pytlock = QCheckBox(".pytlock")
        self.fmt_pytlock.setChecked(True)
        self.fmt_html = QCheckBox(".tlock.html")
        self.fmt_html.setChecked(True)        # Vorauswahl wie im Reiter „Verschlüsseln“
        for box in (self.fmt_pytlock, self.fmt_html):
            box.toggled.connect(lambda on, b=box: self._format_changed(b, on))

        self.outdir = _path_edit(QLineEdit())
        self.outdir.textChanged.connect(self._outdir_changed)
        out_btn = QPushButton(S.BTN_CHOOSE)
        out_btn.clicked.connect(self._choose_outdir)

        self.table = FileTable()
        self.table.setHorizontalHeaderLabels(S.SER_COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                                   | QAbstractItemView.EditTrigger.EditKeyPressed)
        hh = self.table.horizontalHeader()
        for col in range(6):
            mode = (QHeaderView.ResizeMode.Interactive if col in FileTable.WEIGHTS
                    else QHeaderView.ResizeMode.ResizeToContents)
            hh.setSectionResizeMode(col, mode)
        hh.setStretchLastSection(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.table.setWordWrap(False)
        self.table.itemChanged.connect(self._cell_changed)
        self.table.cellDoubleClicked.connect(self._cell_double_clicked)
        self.table.dropped.connect(self.add_paths)
        self.table.setMinimumHeight(180)

        add_btn = QPushButton(S.BTN_ADD_FILES)
        add_btn.clicked.connect(self._choose_files)
        add_dir_btn = QPushButton(S.BTN_CHOOSE_DIR)
        add_dir_btn.clicked.connect(self._choose_dir)
        self.remove_btn = QPushButton(S.BTN_REMOVE)
        self.remove_btn.clicked.connect(self._remove)
        self.up_btn = QPushButton("↑")
        self.up_btn.setFixedWidth(44)
        self.up_btn.setToolTip(S.TIP_UP)
        self.up_btn.clicked.connect(lambda: self._move(-1))
        self.down_btn = QPushButton("↓")
        self.down_btn.setFixedWidth(44)
        self.down_btn.setToolTip(S.TIP_DOWN)
        self.down_btn.clicked.connect(lambda: self._move(1))
        self.ics_btn = QPushButton(S.BTN_ICS)
        self.ics_btn.clicked.connect(self._export_ics)
        self.list_btn = QPushButton(S.BTN_SERIES_LIST)
        self.list_btn.setToolTip(S.RPT_PRIVATE)
        self.list_btn.clicked.connect(self._export_list)

        self.check_lbl = QLabel()
        self.check_lbl.setWordWrap(True)
        self.check_lbl.setTextFormat(Qt.TextFormat.PlainText)
        self.go = QPushButton(S.BTN_RUN_SERIES)
        self.go.clicked.connect(self._run)
        self.row_progress.connect(self._row_progress)
        self.item_done.connect(self._item_done)

        form = _form()
        r0 = QHBoxLayout(); r0.addWidget(self.file, 1); r0.addWidget(file_btn); r0.addWidget(open_btn)
        r0.addWidget(self.new_btn)
        form.addRow(S.SER_LBL_FILE, r0)
        rp = QHBoxLayout(); rp.addWidget(self.prefix, 1); rp.addWidget(self.start_lbl)
        rp.addWidget(self.start_no)
        form.addRow(S.LBL_PREFIX, rp)
        big = QVBoxLayout(); big.setSpacing(0)
        big.addWidget(self.when_big); big.addWidget(self.when_small)
        r1 = QHBoxLayout()
        r1.addWidget(self.first)
        r1.addSpacing(16)
        r1.addLayout(big, 1)
        form.addRow(S.SER_LBL_START, r1)
        r1b = QHBoxLayout()
        r1b.addWidget(self.repeat)
        r1b.addSpacing(12)
        r1b.addWidget(self.every_lbl)
        r1b.addWidget(self.every)
        r1b.addWidget(self.every_unit, 1)
        form.addRow(S.SER_LBL_REPEAT, r1b)
        rl = QHBoxLayout(); rl.addWidget(self.label_tpl, 1); rl.addWidget(self.name_as_label)
        rl.addWidget(self.label_in_name)
        form.addRow(S.SER_LBL_LABEL_TPL, rl)
        form.addRow("", self.pw)
        r2 = QHBoxLayout(); r2.addWidget(self.fmt_pytlock); r2.addWidget(self.fmt_html); r2.addStretch(1)
        form.addRow(S.SER_LBL_FORMAT, r2)
        r3 = QHBoxLayout(); r3.addWidget(self.outdir, 1); r3.addWidget(out_btn)
        form.addRow(S.SER_LBL_OUTDIR, r3)

        btns = QHBoxLayout()
        for b in (add_btn, add_dir_btn, self.remove_btn, self.up_btn, self.down_btn):
            btns.addWidget(b)
        btns.addSpacing(12)
        btns.addWidget(self.ics_btn)
        btns.addWidget(self.list_btn)
        btns.addStretch(1)
        hint = QLabel(S.SER_DROP_HINT)
        hint.setStyleSheet("color: palette(mid);")
        btns.addWidget(hint)

        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.table, 3)
        lay.addLayout(btns)
        lay.addWidget(self.check_lbl)
        lay.addWidget(self.go)
        lay.addLayout(self.progress_row())
        lay.addWidget(self.result, 1)
        self._auto_start()
        self._edit_widgets = [self.file, open_btn, file_btn, self.new_btn, self.prefix, self.pw,
                              self.label_in_name, self.name_as_label,
                              self.start_no, self.first, self.repeat,
                              self.every, self.label_tpl, self.fmt_pytlock, self.fmt_html,
                              self.outdir, out_btn, add_btn, add_dir_btn, self.remove_btn,
                              self.up_btn, self.down_btn, self.ics_btn, self.list_btn]
        self._repeat_changed()

    # --- Modell ---------------------------------------------------------------

    def fmt(self) -> str:
        if self.fmt_pytlock.isChecked() and self.fmt_html.isChecked():
            return "both"
        return "html" if self.fmt_html.isChecked() else "pytlock"

    def series_path(self) -> Path | None:
        p = _user_path(self.file.text())
        if p is not None and not p.name.endswith(seriesmod.SUFFIX):
            p = p.with_name(p.name + seriesmod.SUFFIX)
        return p

    def build_series(self) -> seriesmod.Series:
        rule = seriesmod.Rule(self.first.dateTime().toPython().replace(second=0, microsecond=0),
                              self.repeat.currentData(), self.every.value())
        prefix = naming.normalize(self.prefix.text()) or None
        return seriesmod.Series(rule=rule,
                                items=list(self.items), out_dir=_user_path(self.outdir.text()),
                                fmt=self.fmt(), results=list(self.results),
                                path=self.series_path(), prefix=prefix,
                                start=self.start_no.value(),
                                password=self.pw.enabled(),
                                password_hint=self.pw.hint_text(),
                                label_in_name=self.label_in_name.isChecked())

    def _sync_hint(self, text: str) -> None:
        from .. import prefixes
        pre = naming.normalize(text)
        self.pw.set_prefix(pre, prefixes.hint_for(self.settings, pre))

    def _suggest_file(self) -> None:
        if not self.file_auto:
            return
        from .. import archive
        prefix = naming.normalize(self.prefix.text())
        where = archive.folder(self.settings, prefix)
        if where is not None:
            # Ablageordner: automatisch nummeriert, kein Serienname nötig
            self.file.setText(str(where / (archive.next_series_stem(where, prefix)
                                           + seriesmod.SUFFIX)))
            return
        out = _user_path(self.outdir.text())
        if out is None:
            return
        name = prefix or S.SER_DEFAULT_NAME
        self.file.setText(str(out / (name + seriesmod.SUFFIX)))

    # --- Änderungen -----------------------------------------------------------

    def _changed(self, *_):
        self._suggest_file()
        self.refresh()

    def _auto_start(self) -> None:
        """Startnummer = nächste freie Nummer im Ausgabeordner (solange sie
        nicht von Hand gesetzt oder aus einer Seriendatei geladen wurde)."""
        prefix = naming.normalize(self.prefix.text())
        for w in (self.start_lbl, self.start_no):
            w.setEnabled(bool(prefix) and not self.busy())
        if not prefix or not self.start_auto:
            return
        out = _user_path(self.outdir.text())
        n = naming.next_number(out, prefix) if out is not None else 1
        self.start_no.blockSignals(True)
        self.start_no.setValue(n)
        self.start_no.blockSignals(False)

    def _prefix_changed(self, *_):
        if not self._building:
            self._auto_start()
            self._suggest_file()
        self.refresh()

    def _start_changed(self, *_):
        if not self._building:
            self.start_auto = False
        self.refresh()

    def _file_edited(self, *_):
        self.file_auto = not self.file.text().strip()
        self.refresh()

    def _outdir_changed(self, *_):
        self._suggest_file()
        if not self._building:
            self._auto_start()
        self.refresh()

    def _repeat_changed(self, *_):
        self._sync_every()
        self.refresh()

    def _sync_every(self) -> None:
        """Bei „einmalig“ gibt es keinen Abstand – Feld ausblenden."""
        key = self.repeat.currentData()
        self.every_unit.setText(S.SER_UNITS[key])
        for wdg in (self.every_lbl, self.every, self.every_unit):
            wdg.setVisible(key != "once")

    def _format_changed(self, box: QCheckBox, on: bool):
        if not on and not (self.fmt_pytlock.isChecked() or self.fmt_html.isChecked()):
            box.setChecked(True)     # mindestens ein Format
            return
        self.refresh()

    def confirm_overwrite_labels(self) -> bool:
        return QMessageBox.question(self, S.APP_TITLE, S.SER_ASK_OVERWRITE_LABELS) == \
            QMessageBox.StandardButton.Yes

    def _name_as_label_toggled(self, on: bool) -> None:
        if self._building:
            return
        tpl = NAME_TPL if on else ""
        if not on and self.label_tpl.text().strip() != NAME_TPL:
            return                               # Vorlage wurde schon von Hand geändert
        self.label_tpl.setText(tpl)
        if not self._template_edited(tpl):
            self._sync_name_box()                # abgelehnt: Kästchen zurücksetzen

    def _sync_name_box(self) -> None:
        self.name_as_label.blockSignals(True)
        self.name_as_label.setChecked(self.label_tpl.text().strip() == NAME_TPL)
        self.name_as_label.blockSignals(False)

    def _show_template(self, tpl: str) -> None:
        self.label_tpl.blockSignals(True)
        self.label_tpl.setText(tpl)
        self.label_tpl.blockSignals(False)
        self._sync_name_box()
        self.label_tpl.setPlaceholderText(S.SER_LABEL_INDIVIDUAL if self._labels_custom
                                          else S.SER_LABEL_HINT)

    def _template_edited(self, text: str):
        """Die Vorlage gilt für alle Zeilen; einzelne lassen sich danach in der
        Tabelle ändern. Sind Zeilen einzeln vergeben, wird vorher gefragt."""
        if self._labels_custom and any(it.label for it in self.items):
            if not self.confirm_overwrite_labels():
                self._show_template("")
                return False
        self._labels_custom = False
        self.label_tpl.setPlaceholderText(S.SER_LABEL_HINT)
        tpl = text.strip()
        for i, it in enumerate(self.items, 1):
            it.label = seriesmod.expand_label(tpl, i, it.source)
        self._sync_name_box()
        self.refresh()
        return True

    def _cell_changed(self, cell: QTableWidgetItem):
        if self._building or cell.column() != COL_LABEL:
            return
        row = cell.row()
        if 0 <= row < len(self.items):
            self.items[row].label = cell.text().strip()[:200] or None
            # passt die Liste nicht mehr zur Vorlage: Vorlage leeren, Hinweis zeigen
            tpl = infer_template([it.label for it in self.items], [it.source for it in self.items])
            self._labels_custom = not tpl and any(it.label for it in self.items)
            self._show_template(tpl)
            self.refresh()

    # --- Dateien --------------------------------------------------------------

    def add_paths(self, paths: list[Path]) -> None:
        if self.busy():
            return
        known = {str(it.source) for it in self.items}
        tpl = self.label_tpl.text().strip()
        for p in paths:
            p = Path(p)
            if str(p) in known:
                continue
            known.add(str(p))
            n = len(self.items) + 1
            self.items.append(seriesmod.Item(p, seriesmod.expand_label(tpl, n, p)))
        if self.items and not self.outdir.text().strip():
            self.outdir.setText(str(self.items[0].source.parent))
        self.refresh()

    def _choose_files(self):
        fns, _ = QFileDialog.getOpenFileNames(self, S.BTN_ADD_FILES)
        if fns:
            self.add_paths([Path(f) for f in fns])

    def _choose_dir(self):
        d = QFileDialog.getExistingDirectory(self, S.BTN_CHOOSE_DIR)
        if d:
            self.add_paths([Path(d)])

    def selected_rows(self) -> list[int]:
        return sorted({i.row() for i in self.table.selectedIndexes()})

    def _relabel(self):
        tpl = self.label_tpl.text().strip()
        if tpl:
            for i, it in enumerate(self.items, 1):
                it.label = tpl.replace("{n}", str(i))

    def _remove(self):
        rows = self.selected_rows()
        for r in reversed(rows):
            if 0 <= r < len(self.items):
                del self.items[r]
        self._relabel()
        self.refresh()

    def _move(self, delta: int):
        rows = self.selected_rows()
        if len(rows) != 1:
            return
        r, t = rows[0], rows[0] + delta
        if not (0 <= t < len(self.items)):
            return
        self.items[r], self.items[t] = self.items[t], self.items[r]
        self._relabel()
        self.refresh()
        self.table.selectRow(t)

    # --- Termin festlegen -----------------------------------------------------

    def _cell_double_clicked(self, row: int, col: int) -> None:
        if col == COL_TIME and not self.busy():
            self._pin_dialog(row)

    def pin_row(self, row: int, when: datetime | None) -> bool:
        """Termin einer Zeile festlegen (when) oder wieder der Regel überlassen
        (None). Fertige Dateien behalten ihren Termin."""
        if not (0 <= row < len(self.plan)):
            return False
        e = self.plan[row]
        if e.done:
            QMessageBox.information(self, S.APP_TITLE, S.PIN_DONE.format(n=e.index))
            return False
        self.items[row].pinned = when.replace(second=0, microsecond=0) if when else None
        self.refresh()
        return True

    def _pin_dialog(self, row: int) -> None:
        if not (0 <= row < len(self.plan)):
            return
        e = self.plan[row]
        if e.done:
            QMessageBox.information(self, S.APP_TITLE, S.PIN_DONE.format(n=e.index))
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(S.PIN_TITLE.format(n=e.index))
        edit = QDateTimeEdit(QDateTime(QDate(e.time.year, e.time.month, e.time.day),
                                       QTime(e.time.hour, e.time.minute)))
        edit.setCalendarPopup(True)
        edit.setDisplayFormat("dd.MM.yyyy HH:mm")
        box = QDialogButtonBox()
        pin = box.addButton(S.BTN_PIN, QDialogButtonBox.ButtonRole.AcceptRole)
        unpin = box.addButton(S.BTN_UNPIN, QDialogButtonBox.ButtonRole.ResetRole)
        unpin.setEnabled(e.pinned)
        box.addButton(QDialogButtonBox.StandardButton.Cancel)
        choice = {}
        pin.clicked.connect(lambda: (choice.setdefault("when", edit.dateTime().toPython()),
                                     dlg.accept()))
        unpin.clicked.connect(lambda: (choice.setdefault("when", None), dlg.accept()))
        box.rejected.connect(dlg.reject)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(S.PIN_TEXT.format(file=e.item.source.name)))
        lay.addWidget(edit)
        lay.addWidget(box)
        if dlg.exec() == QDialog.DialogCode.Accepted and "when" in choice:
            self.pin_row(row, choice["when"])

    # --- Kalender -------------------------------------------------------------

    def _export_ics(self) -> None:
        ser = self.build_series()
        try:
            plan = ser.plan()
        except seriesmod.SeriesError as exc:
            QMessageBox.warning(self, S.APP_TITLE, str(exc))
            return
        if not plan:
            return
        fn, _ = QFileDialog.getSaveFileName(self, S.BTN_ICS, str(seriesmod.ics_path(ser)),
                                            "iCalendar (*.ics)")
        if fn and self._private_ok(Path(fn), ser):
            self.write_ics(Path(fn), ser, plan)

    def write_ics(self, path: Path, ser=None, plan=None) -> None:
        ser = ser or self.build_series()
        plan = plan if plan is not None else ser.plan()
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            seriesmod.write_ics(ser, path, plan)
        except OSError as exc:
            QMessageBox.warning(self, S.APP_TITLE, S.MSG_ERROR.format(detail=exc))
            return
        self.result.setPlainText(S.ICS_SAVED.format(path=path, n=len({e.time for e in plan})))

    # --- Serienliste (PDF) ----------------------------------------------------

    def list_path(self, ser) -> Path:
        ics = seriesmod.ics_path(ser)
        return ics.with_name(ics.stem + S.RPT_SERIES_SUFFIX)

    def _export_list(self) -> None:
        ser = self.build_series()
        fn, _ = QFileDialog.getSaveFileName(self, S.BTN_SERIES_LIST, str(self.list_path(ser)),
                                            "PDF (*.pdf)")
        if fn and self._private_ok(Path(fn), ser):
            self.write_list(Path(fn))

    def _private_ok(self, path: Path, ser) -> bool:
        from .app import confirm_private_place
        near = [ser.output_dir()] + [it.source.parent for it in ser.items]
        return confirm_private_place(self, path, near)

    def write_list(self, path: Path) -> None:
        from .. import report
        from .report_pdf import write_pdf
        try:
            ser = self.build_series()
            secret = self.pw.password() if (ser.password and self.pw.in_receipt()) else None
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            write_pdf(report.series_html(ser, password=secret), path,
                      title=S.RPT_SERIES_TITLE, landscape=True,
                      header=S.RPT_CONFIDENTIAL if secret else None)
        except (OSError, seriesmod.SeriesError) as exc:
            QMessageBox.warning(self, S.APP_TITLE, S.MSG_ERROR.format(detail=exc))
            return
        self.result.setPlainText(S.RPT_SAVED.format(path=path))

    def _choose_outdir(self):
        d = QFileDialog.getExistingDirectory(self, S.SER_LBL_OUTDIR, self.outdir.text())
        if d:
            self.outdir.setText(d)

    def _choose_file(self):
        fn, _ = QFileDialog.getSaveFileName(self, S.SER_LBL_FILE, self.file.text(),
                                            f"pytlock (*{seriesmod.SUFFIX})")
        if fn:
            self.file.setText(fn)
            self.file_auto = False
            self.refresh()

    # --- Laden ----------------------------------------------------------------

    def _open(self):
        fn, _ = QFileDialog.getOpenFileName(self, S.BTN_OPEN, self.outdir.text(),
                                            f"pytlock (*{seriesmod.SUFFIX})")
        if fn:
            self.load(Path(fn))

    def load(self, path: Path) -> bool:
        try:
            ser = seriesmod.Series.load(path)
        except seriesmod.SeriesError as exc:
            QMessageBox.warning(self, S.APP_TITLE, str(exc))
            return False
        self.set_series(ser)
        self.result.setPlainText(S.SER_OPENED.format(path=path))
        return True

    def set_series(self, ser: seriesmod.Series) -> None:
        self._building = True
        try:
            self.loaded_path = ser.path
            self.file_auto = False
            self.items = list(ser.items)
            self.results = list(ser.results)
            self.prefix.setText(ser.prefix or "")
            self.start_no.setValue(int(ser.start))
            self.start_auto = False          # Nummern der Serie bleiben fest
            self.pw.set_series(ser.password, ser.password_hint)
            r = ser.rule.start
            self.first.setDateTime(QDateTime(QDate(r.year, r.month, r.day), QTime(r.hour, r.minute)))
            self.repeat.setCurrentIndex(seriesmod.REPEATS.index(ser.rule.repeat))
            self.every.setValue(int(ser.rule.every))
            tpl = infer_template([it.label for it in ser.items], [it.source for it in ser.items])
            self._labels_custom = not tpl and any(it.label for it in ser.items)
            self._show_template(tpl)
            self.label_in_name.setChecked(ser.label_in_name)
            self.fmt_pytlock.setChecked(ser.fmt in ("pytlock", "both"))
            self.fmt_html.setChecked(ser.fmt in ("html", "both"))
            self.outdir.setText(str(ser.output_dir()))
            self.file.setText(str(ser.path) if ser.path else "")
        finally:
            self._building = False
        self._auto_start()
        self.refresh()

    # --- Anzeige --------------------------------------------------------------

    def _update_when(self) -> None:
        """Erster und letzter Termin wie im Verschlüsseln-Reiter: verbindlich ist
        die erste drand-Runde zum Termin oder danach (Rechnung ohne Netz)."""
        from .app import binding_texts
        first = self.first.dateTime().toPython().replace(second=0, microsecond=0).astimezone()
        big, small, past = binding_texts(first)
        times = sorted({e.time for e in self.plan})
        if len(times) > 1:
            small += " · " + S.SER_LAST_TERM.format(n=len(times),
                                                     last=seriesmod.fmt_time(times[-1]))
        self.when_big.setText(big)
        self.when_big.setStyleSheet("color: #d93025;" if past else "")
        self.when_small.setText(small)

    def refresh(self) -> None:
        if self._building:
            return
        ser = self.build_series()
        try:
            self.plan = ser.plan()
        except seriesmod.SeriesError as exc:
            self.plan = []
            self.check_lbl.setText(str(exc))
            return
        self._update_when()
        self._building = True
        try:
            self.table.setRowCount(len(self.plan))
            for row, e in enumerate(self.plan):
                time = seriesmod.fmt_time(e.time) + (f"  ({S.SER_PINNED})" if e.pinned else "")
                label = e.item.label or ""
                status = self.row_state.get(e.index) or (
                    S.SER_STATUS_DONE if e.done else S.SER_STATUS_OPEN)
                values = [str(e.index), time, e.item.source.name, label,
                          _outputs_text(e.outputs), status]
                for col, val in enumerate(values):
                    cell = QTableWidgetItem(val)
                    flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                    if col == COL_LABEL and not self.busy():
                        flags |= Qt.ItemFlag.ItemIsEditable
                    cell.setFlags(flags)
                    if col == COL_TIME:
                        cell.setToolTip(S.TIP_PIN)
                    elif col == COL_FILE:
                        cell.setToolTip(str(e.item.source))
                    elif col == COL_OUT:
                        cell.setToolTip("\n".join(str(o) for o in e.outputs))
                    elif col == COL_STATUS:
                        cell.setToolTip(status)
                    if e.group is not None:
                        cell.setBackground(QBrush(group_color(e.group)))
                    self.table.setItem(row, col, cell)
        finally:
            self._building = False
        self.table.resizeColumnsToContents()
        self.table.fit_columns()
        self._show_check(ser)

    def _show_check(self, ser: seriesmod.Series) -> None:
        self.ics_btn.setEnabled(bool(self.items) and not self.busy())
        self.list_btn.setEnabled(bool(self.items) and not self.busy())
        if not self.items:
            self.check_lbl.setText("")
            self.check_lbl.setStyleSheet("")
            self.go.setEnabled(False)
            return
        c = seriesmod.check(ser, self.plan)
        errors = list(c.errors)
        p = ser.path
        if p is None:
            errors.append(S.SER_NO_FILE)
        elif p.exists() and p != self.loaded_path:
            errors.append(S.SER_FILE_EXISTS_GUI.format(path=p))
        if self.pw.problem():
            errors.append(self.pw.problem())
        lines = ([S.SER_CHECK_HEAD] + ["• " + e for e in errors] if errors else []) + c.notes
        self.check_lbl.setText("\n".join(lines))
        self.check_lbl.setStyleSheet("color: #d93025;" if errors else "color: palette(mid);")
        self.go.setEnabled(not errors and not self.busy())

    # --- Lauf -----------------------------------------------------------------

    def _run(self):
        ser = self.build_series()
        plan = ser.plan()
        c = seriesmod.check(ser, plan)
        if ser.path is None or (ser.path.exists() and ser.path != self.loaded_path) or c.errors \
                or self.pw.problem():
            self.refresh()
            return
        from .app import password_watchdog
        problem = password_watchdog(self, self.settings, ser.prefix, self.pw.password())
        if problem:
            self.result.setPlainText(S.MSG_ERROR.format(detail=problem))
            return
        if ser.path != self.loaded_path and not self._private_ok(ser.path, ser):
            return
        try:
            ser.path.parent.mkdir(parents=True, exist_ok=True)
            ser.save()
        except OSError as exc:
            QMessageBox.warning(self, S.APP_TITLE, S.MSG_ERROR.format(detail=exc))
            return
        self.loaded_path = ser.path
        self.start_auto = False              # ab jetzt feste Nummern
        if ser.prefix:
            self.settings.prefix = self.prefix.text().strip()
            try:
                Settings.save_value("prefix", self.settings.prefix)
            except OSError:
                pass
        self.row_state = {e.index: S.SER_STATUS_WAIT for e in plan if not e.done}
        self._running = ser
        self._total = sum(1 for e in plan if not e.done)
        self._finished = 0
        st = self.settings
        password = self.pw.password()

        def job(cancel, progress):
            return seriesmod.run(
                ser, drand=st.drand(), tle=st.tle(), tsas=st.tsas, post=st.post,
                anchors=st.anchors, cancel=cancel,
                progress=lambda n, ph, d, t: self.row_progress.emit(n, ph, d, t),
                on_item=self.item_done.emit,
                notify=lambda msg: progress(msg, 0, 0), password=password)

        self.start_job(job)

    def start_job(self, job) -> None:
        for w in self._edit_widgets:
            w.setEnabled(False)
        self.start(job, self._done, [self.go])
        self.refresh()

    def _row_progress(self, n: int, phase: str, done: int, total: int) -> None:
        text = PHASES.get(phase, phase).rstrip(" …")
        pct = 100 * done // total if total > 0 else 0
        self.row_state[n] = S.SER_STATUS_RUNNING.format(phase=text, pct=pct)
        self.phase.setText(S.SER_PROGRESS.format(n=n) + text)
        if self._total:
            part = done / total if total > 0 else 0
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(1000 * (self._finished + part) / self._total))
        self._update_row(n)

    def _item_done(self, o: seriesmod.Outcome) -> None:
        if o.skipped:
            return
        self._finished += 1
        self.row_state[o.index] = (S.SER_STATUS_DONE if o.ok
                                   else S.SER_STATUS_FAILED.format(error=o.error))
        if self._running is not None:
            self.results = list(self._running.results)
        self._update_row(o.index)

    def _update_row(self, n: int) -> None:
        row = n - 1
        cell = self.table.item(row, COL_STATUS)
        if cell is not None:
            self._building = True
            try:
                cell.setText(self.row_state.get(n, ""))
                cell.setToolTip(cell.text())
            finally:
                self._building = False

    def confirm_new_series(self, n_open: int) -> bool:
        return QMessageBox.question(self, S.APP_TITLE, S.SER_ASK_NEW.format(n=n_open)) == \
            QMessageBox.StandardButton.Yes

    def new_series(self) -> bool:
        """Neue Serie beginnen: Liste, Ergebnisse, Vorlage, Ausgabeordner und die
        Verbindung zur Seriendatei leeren. Kennzeichen, Kennwort, Formate und
        Regel bleiben (jahrgangsweises Arbeiten). Es werden keine Dateien gelöscht."""
        if self.busy():
            return False
        n_open = sum(1 for e in self.plan if not e.done)
        if n_open and not self.confirm_new_series(n_open):
            return False
        self._building = True
        try:
            self.items, self.results, self.row_state, self.plan = [], [], {}, []
            self.loaded_path = None              # alte Seriendatei bleibt unangetastet
            self.file_auto = True
            self.file.setText("")
            self.outdir.setText("")              # folgt wieder der ersten neuen Datei
            self._labels_custom = False
            self._show_template("")
            self.start_auto = True               # nächste freie Nummer im neuen Ordner
        finally:
            self._building = False
        self._auto_start()
        self.refresh()
        self.result.setPlainText(S.SER_NEW_DONE)
        return True

    def _finish(self) -> None:
        super()._finish()
        for w in self._edit_widgets:
            w.setEnabled(True)
        self._auto_start()                   # Startnummer nur mit Kennzeichen aktiv
        if self._running is not None:
            self.results = list(self._running.results)
        self._running = None
        # Fehlertexte behalten, Laufzustände (wartet/läuft) verwerfen
        self.row_state = {n: t for n, t in self.row_state.items()
                          if t not in (S.SER_STATUS_WAIT, S.SER_STATUS_DONE)
                          and not t.startswith(S.SER_STATUS_RUNNING.split("{")[0])}
        self.refresh()

    def confirm_without_password(self, prefix: str) -> bool:
        return QMessageBox.question(self, S.APP_TITLE, S.PFX_ASK_NO_PW.format(prefix=prefix)) == \
            QMessageBox.StandardButton.Yes

    def _done(self, outcomes: list[seriesmod.Outcome]) -> None:
        ok = sum(1 for o in outcomes if o.ok and not o.skipped)
        failed = [o for o in outcomes if not o.ok]
        skipped = sum(1 for o in outcomes if o.skipped)
        lines = [S.SER_SUMMARY.format(ok=ok, total=len(outcomes), failed=len(failed),
                                      skipped=skipped)]
        lines += [S.SER_ITEM_FAIL.format(n=o.index, error=o.error) for o in failed]
        lines += [S.SER_SAVED.format(path=self.loaded_path), "", S.MSG_SOURCE_WARNING]
        from .. import prefixes
        pre = naming.normalize(self.prefix.text()) or None
        if ok and prefixes.remember(self.settings, pre, self.pw.password(), self.pw.hint_text()):
            lines.append(S.PFX_REMEMBERED.format(prefix=pre))
        self.result.setPlainText("\n".join(lines))

    # --- Sprachwechsel --------------------------------------------------------

    def get_state(self) -> dict:
        return {"items": list(self.items), "results": list(self.results),
                "loaded": self.loaded_path, "file": self.file.text(),
                "file_auto": self.file_auto,
                "prefix": self.prefix.text(), "start_no": self.start_no.value(),
                "start_auto": self.start_auto,
                "start": self.first.dateTime(), "repeat": self.repeat.currentIndex(),
                "every": self.every.value(), "tpl": self.label_tpl.text(),
                "fmt_p": self.fmt_pytlock.isChecked(), "fmt_h": self.fmt_html.isChecked(),
                "outdir": self.outdir.text(), "result": self.result.toPlainText(),
                "row_state": dict(self.row_state), "pw": self.pw.state(),
                "label_in_name": self.label_in_name.isChecked(),
                "labels_custom": self._labels_custom}

    def set_state(self, st: dict) -> None:
        self._building = True
        try:
            self.items, self.results = st["items"], st["results"]
            self.loaded_path, self.file_auto = st["loaded"], st["file_auto"]
            self.prefix.setText(st["prefix"])
            self.start_no.setValue(st["start_no"])
            self.start_auto = st["start_auto"]
            self.first.setDateTime(st["start"])
            self.repeat.setCurrentIndex(st["repeat"])
            self.every.setValue(st["every"])
            self.label_tpl.setText(st["tpl"])
            self.fmt_html.setChecked(st["fmt_h"])
            self.fmt_pytlock.setChecked(st["fmt_p"])
            self.outdir.setText(st["outdir"])
            self.file.setText(st["file"])
            self.row_state = st["row_state"]
            self.pw.set_state(st["pw"])
            self.label_in_name.setChecked(st["label_in_name"])
            self._labels_custom = st["labels_custom"]
        finally:
            self._building = False
        self.result.setPlainText(st["result"])
        self._sync_every()
        self.refresh()

