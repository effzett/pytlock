"""Kennwort als zweites Schloss: Eingabe beim Verschlüsseln (Verschlüsseln-
und Serien-Reiter) und Abfrage beim Entschlüsseln.

Das Kennwort lebt nur im Speicher der laufenden Sitzung; es wird weder in den
Einstellungen noch in der Seriendatei gespeichert."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QInputDialog, QLabel, QLineEdit,
                               QWidget)

from .. import strings as S

MIN_RECOMMENDED = 8
SECRET_RED = "#8B0000"


class PasswordBox(QWidget):
    changed = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.enable = QCheckBox(S.PW_ENABLE)
        self.enable.setToolTip(S.PW_ENABLE_TIP)
        self.pw1 = QLineEdit()
        self.pw2 = QLineEdit()
        for w, ph in ((self.pw1, S.PW_PLACEHOLDER), (self.pw2, S.PW_AGAIN_PLACEHOLDER)):
            w.setEchoMode(QLineEdit.EchoMode.Password)
            w.setPlaceholderText(ph)
            w.textChanged.connect(self._update)
        self.show_pw = QCheckBox(S.PW_SHOW)
        self.show_pw.toggled.connect(self._toggle_echo)
        self.hint = QLineEdit()
        self.hint.setPlaceholderText(S.PW_HINT_PLACEHOLDER)
        self.hint.setToolTip(S.PW_HINT_TIP)
        self.hint.setMaxLength(80)
        self.hint.textEdited.connect(self._hint_edited)
        self.hint.textChanged.connect(lambda *_: self.changed.emit())
        self.receipt = QCheckBox(S.PW_IN_RECEIPT)
        self.receipt.setToolTip(S.PW_IN_RECEIPT_TIP)
        self.receipt.setChecked(False)
        self.receipt.toggled.connect(self._receipt_toggled)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self._hint_manual = False
        self._prefix = ""

        self.fields = QWidget()
        g = QGridLayout(self.fields)
        g.setContentsMargins(22, 0, 0, 0)
        g.addWidget(self.pw1, 0, 0)
        g.addWidget(self.pw2, 0, 1)
        g.addWidget(self.show_pw, 0, 2)
        g.addWidget(QLabel(S.PW_LBL_HINT), 1, 0)
        g.addWidget(self.hint, 1, 1, 1, 2)
        g.addWidget(self.receipt, 2, 0, 1, 3)
        g.addWidget(self.status, 3, 0, 1, 3)
        lay = QGridLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.enable, 0, 0)
        lay.addWidget(self.fields, 1, 0)
        self.enable.toggled.connect(self._update)
        self._update()

    # --- Zustand ------------------------------------------------------------

    def enabled(self) -> bool:
        return self.enable.isChecked()

    def password(self) -> str | None:
        """Das Kennwort, wenn aktiv und beide Eingaben übereinstimmen."""
        if not self.enabled() or self.problem():
            return None
        return self.pw1.text()

    def hint_text(self) -> str | None:
        return (self.hint.text().strip() or None) if self.enabled() else None

    def in_receipt(self) -> bool:
        return self.enabled() and self.receipt.isChecked()

    def problem(self) -> str | None:
        if not self.enabled():
            return None
        if not self.pw1.text():
            return S.PW_MISSING_GUI
        if self.pw1.text() != self.pw2.text():
            return S.PW_MISMATCH
        return None

    def set_prefix(self, prefix: str, known_hint: str | None = None) -> None:
        """Hinweis zum Kennzeichen: aus der Kennzeichen-Tabelle, sonst das
        Kennzeichen selbst (solange nicht von Hand geändert)."""
        self._prefix = prefix or ""
        if known_hint:
            self._hint_manual = False
            self.hint.setText(known_hint)
        elif not self._hint_manual:
            self.hint.setText(self._prefix)

    def set_series(self, enabled: bool, hint: str | None) -> None:
        """Beim Laden einer Serie: Schutz und Hinweis übernehmen, Kennwort neu eingeben."""
        self.enable.setChecked(enabled)
        self.pw1.clear()
        self.pw2.clear()
        self._hint_manual = bool(hint) and hint != self._prefix
        self.hint.setText(hint or self._prefix)

    def state(self) -> dict:
        return {"on": self.enabled(), "pw1": self.pw1.text(), "pw2": self.pw2.text(),
                "hint": self.hint.text(), "manual": self._hint_manual,
                "receipt": self.receipt.isChecked()}

    def set_state(self, st: dict) -> None:
        self.enable.setChecked(st["on"])
        self.pw1.setText(st["pw1"])
        self.pw2.setText(st["pw2"])
        self.hint.setText(st["hint"])
        self._hint_manual = st["manual"]
        self.receipt.setChecked(st["receipt"])

    # --- intern -------------------------------------------------------------

    def _hint_edited(self, *_):
        self._hint_manual = True

    def _toggle_echo(self, on: bool):
        mode = QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password
        self.pw1.setEchoMode(mode)
        self.pw2.setEchoMode(mode)

    def _receipt_toggled(self, on: bool):
        self.receipt.setStyleSheet(f"color: {SECRET_RED}; font-weight: bold;" if on else "")
        self.changed.emit()

    def _update(self, *_):
        self.fields.setVisible(self.enabled())
        p = self.problem()
        if p and (self.pw1.text() or self.pw2.text()):
            self.status.setText(p)
            self.status.setStyleSheet("color: #d93025;")
        elif self.enabled() and 0 < len(self.pw1.text()) < MIN_RECOMMENDED:
            self.status.setText(S.PW_SHORT.format(n=MIN_RECOMMENDED) + " " + S.PW_FORGET)
            self.status.setStyleSheet("color: #b06000;")
        else:
            self.status.setText(S.PW_FORGET)
            self.status.setStyleSheet("color: palette(mid);")
        self.changed.emit()


def ask_password(parent: QWidget | None, hint: str | None, wrong: bool) -> str | None:
    """Kennwort beim Entschlüsseln abfragen. None = abgebrochen."""
    text = (S.PW_ASK_WRONG + "\n\n" if wrong else "") + S.E_PASSWORD_REQUIRED
    if hint:
        text += "\n" + S.PW_HINT_SHOW.format(hint=hint)
    pw, ok = QInputDialog.getText(parent, S.PW_ASK_TITLE, text, QLineEdit.EchoMode.Password)
    return pw if ok and pw else None
