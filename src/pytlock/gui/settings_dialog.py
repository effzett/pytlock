"""Einstellungsdialog: Ablageordner und Kennzeichen-Tabelle (Hinweis, Prüfwert).

Schreibt in ~/.pytlock.json; andere Einträge dort bleiben unverändert."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from .. import strings as S
from ..config import Settings

COL_PREFIX, COL_HINT, COL_CHECK, COL_ON = range(4)


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle(S.SET_TITLE)
        self.resize(720, 480)

        # Ablageordner
        self.archive = QLineEdit(settings.archive_dir or "")
        self.archive.setPlaceholderText(S.SET_ARCHIVE_HINT)
        self.archive.setToolTip(S.SET_ARCHIVE_TIP)
        pick = QPushButton(S.BTN_CHOOSE)
        pick.clicked.connect(self._choose)
        self.by_prefix = QCheckBox(S.SET_BY_PREFIX)
        self.by_prefix.setChecked(settings.archive_by_prefix)
        box1 = QGroupBox(S.SET_GRP_ARCHIVE)
        f1 = QFormLayout(box1)
        r = QHBoxLayout(); r.addWidget(self.archive, 1); r.addWidget(pick)
        f1.addRow(S.SET_LBL_ARCHIVE, r)
        f1.addRow("", self.by_prefix)
        info = QLabel(S.SET_ARCHIVE_INFO)
        info.setWordWrap(True)
        info.setStyleSheet("color: palette(mid);")
        f1.addRow("", info)

        # Kennzeichen-Tabelle
        self.bind = QCheckBox(S.SET_BIND)
        self.bind.setToolTip(S.SET_BIND_TIP)
        self.bind.setChecked(settings.bind_password)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(S.SET_COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(COL_PREFIX, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(COL_HINT, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(COL_CHECK, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(COL_ON, QHeaderView.ResizeMode.ResizeToContents)
        self.remove_btn = QPushButton(S.SET_REMOVE)
        self.remove_btn.setToolTip(S.SET_REMOVE_TIP)
        self.remove_btn.clicked.connect(self._remove)
        self.reset_btn = QPushButton(S.SET_RESET_CHECK)
        self.reset_btn.setToolTip(S.SET_RESET_CHECK_TIP)
        self.reset_btn.clicked.connect(self._reset_check)
        box2 = QGroupBox(S.SET_GRP_PREFIXES)
        v2 = QVBoxLayout(box2)
        v2.addWidget(self.bind)
        v2.addWidget(self.table, 1)
        rb = QHBoxLayout(); rb.addWidget(self.remove_btn); rb.addWidget(self.reset_btn)
        rb.addStretch(1)
        v2.addLayout(rb)
        info2 = QLabel(S.SET_PREFIX_INFO)
        info2.setWordWrap(True)
        info2.setStyleSheet("color: palette(mid);")
        v2.addWidget(info2)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(box1)
        lay.addWidget(box2, 1)
        lay.addWidget(buttons)

        self._table = {k: dict(v) for k, v in (settings.prefixes or {}).items()}
        self._fill()

    # --- Tabelle --------------------------------------------------------------

    def _fill(self) -> None:
        self.table.setRowCount(0)
        for prefix in sorted(self._table):
            e = self._table[prefix]
            row = self.table.rowCount()
            self.table.insertRow(row)
            it = QTableWidgetItem(prefix)
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.table.setItem(row, COL_PREFIX, it)
            self.table.setItem(row, COL_HINT, QTableWidgetItem(e.get("hint") or ""))
            chk = QTableWidgetItem(S.SET_CHECK_YES if e.get("check") else "—")
            chk.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.table.setItem(row, COL_CHECK, chk)
            on = QTableWidgetItem()
            on.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable
                        | Qt.ItemFlag.ItemIsSelectable)
            on.setCheckState(Qt.CheckState.Unchecked if e.get("check_on") is False
                             else Qt.CheckState.Checked)
            self.table.setItem(row, COL_ON, on)

    def _read_table(self) -> None:
        for row in range(self.table.rowCount()):
            prefix = self.table.item(row, COL_PREFIX).text()
            e = self._table.get(prefix)
            if e is None:
                continue
            hint = self.table.item(row, COL_HINT).text().strip()
            if hint:
                e["hint"] = hint
            else:
                e.pop("hint", None)
            e["check_on"] = self.table.item(row, COL_ON).checkState() == Qt.CheckState.Checked

    def _selected_prefixes(self) -> list[str]:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return [self.table.item(r, COL_PREFIX).text() for r in rows]

    def _remove(self) -> None:
        self._read_table()
        for p in self._selected_prefixes():
            self._table.pop(p, None)
        self._fill()

    def _reset_check(self) -> None:
        """Prüfwert verwerfen; beim nächsten Lauf mit Kennwort wird er neu angelegt."""
        self._read_table()
        for p in self._selected_prefixes():
            self._table.get(p, {}).pop("check", None)
        self._fill()

    def _choose(self) -> None:
        d = QFileDialog.getExistingDirectory(self, S.SET_LBL_ARCHIVE, self.archive.text())
        if d:
            self.archive.setText(d)

    # --- Übernehmen -----------------------------------------------------------

    def apply(self) -> None:
        self._read_table()
        s = self.settings
        s.archive_dir = self.archive.text().strip() or None
        s.archive_by_prefix = self.by_prefix.isChecked()
        s.bind_password = self.bind.isChecked()
        s.prefixes = self._table
        try:
            Settings.save_value("archive_dir", s.archive_dir or "")
            Settings.save_value("archive_by_prefix", s.archive_by_prefix)
            Settings.save_value("bind_password", s.bind_password)
            Settings.save_value("prefixes", s.prefixes)
        except OSError:
            pass
