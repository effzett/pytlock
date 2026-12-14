"""Kennzeichen-Tabelle: Hinweis und Prüfwert je Kennzeichen.

Der Prüfwert ist ein „Wachhund“: Er verrät das Kennwort nicht, merkt aber,
wenn zu einem Kennzeichen ein anderes Kennwort als bisher benutzt wird – etwa
weil beim Wechsel auf einen neuen Jahrgang das Kennwort nicht umgestellt
wurde. Das Kennwort selbst wird nie gespeichert.

Prüfwert: scrypt mit eigenem Salt und demselben Aufwand wie die
Kennwortschicht (age, log2 N = 18), damit er nicht leichter zu erraten ist als
die Container selbst. Gespeichert in ~/.pytlock.json unter "prefixes".
"""
from __future__ import annotations

import base64
import hmac
import os

from . import agepw

SCHEME = "scrypt-v1"
LABEL = b"pytlock-prefix-check/v1"


def make_check(password: str, log_n: int | None = None) -> str:
    log_n = log_n or agepw.LOG_N
    salt = os.urandom(16)
    h = agepw._scrypt(agepw._password_bytes(password), LABEL + salt, log_n)
    b = lambda x: base64.b64encode(x).decode("ascii")  # noqa: E731
    return f"{SCHEME}${log_n}${b(salt)}${b(h)}"


def verify(password: str, check: str) -> bool:
    try:
        scheme, log_n, salt, h = check.split("$")
        if scheme != SCHEME:
            return False
        want = base64.b64decode(h)
        got = agepw._scrypt(agepw._password_bytes(password), LABEL + base64.b64decode(salt),
                            int(log_n))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(want, got)


def entry(settings, prefix: str | None) -> dict | None:
    if not prefix:
        return None
    e = (settings.prefixes or {}).get(prefix)
    return e if isinstance(e, dict) else None


def hint_for(settings, prefix: str | None) -> str | None:
    e = entry(settings, prefix)
    h = (e or {}).get("hint")
    return h if isinstance(h, str) and h else None


def problem(settings, prefix: str | None, password: str | None) -> str | None:
    """None, wenn alles passt; sonst die Meldung, warum nicht verschlüsselt wird."""
    from . import strings as S
    if not (password and prefix and settings.bind_password):
        return None
    e = entry(settings, prefix)
    if not e or not e.get("check") or e.get("check_on") is False:
        return None
    if verify(password, e["check"]):
        return None
    return S.PFX_MISMATCH.format(prefix=prefix)


def remember(settings, prefix: str | None, password: str | None, hint: str | None) -> bool:
    """Nach einem erfolgreichen Lauf: Hinweis merken und – falls noch keiner da ist –
    den Prüfwert anlegen. True, wenn ein neuer Prüfwert angelegt wurde."""
    if not prefix:
        return False
    table = dict(settings.prefixes or {})
    e = dict(table.get(prefix) or {})
    created = False
    if hint:
        e["hint"] = hint
    if password and settings.bind_password and not e.get("check"):
        e["check"] = make_check(password)
        e.setdefault("check_on", True)
        created = True
    if e == (table.get(prefix) or {}):
        return False
    table[prefix] = e
    settings.prefixes = table
    try:
        type(settings).save_value("prefixes", table)
    except OSError:
        pass
    return created
