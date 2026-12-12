"""Sprachweiche für alle Texte (Oberfläche, Kommandozeile, Fehlermeldungen).

Aufrufer schreiben weiter ``S.NAME``; der Name wird bei jedem Zugriff in der
aktuell gewählten Sprache nachgeschlagen (strings_de.py bzw. strings_en.py).
Ohne set_language() gilt Deutsch – so bleiben Tests und Bibliotheksnutzung
unabhängig von der Systemsprache. Die Programme (GUI, CLI) wählen die Sprache
beim Start mit detect_language().
"""
from __future__ import annotations

import locale
import os
from types import ModuleType

from . import strings_de, strings_en

LANGUAGES: dict[str, str] = {"de": "Deutsch", "en": "English"}
_CATALOGS: dict[str, ModuleType] = {"de": strings_de, "en": strings_en}
_current = "de"


def normalize(code: str | None) -> str | None:
    """'de_DE.UTF-8', 'de-AT', 'DE' -> 'de'; 'en_US' -> 'en'; sonst None."""
    if not code:
        return None
    c = code.strip().replace("-", "_").split("_")[0].split(".")[0].lower()
    return c if c in LANGUAGES else None


def system_language() -> str | None:
    """Sprache des Betriebssystems ohne Qt (für die Kommandozeile)."""
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        val = os.environ.get(var)
        if val:
            return val.split(":")[0]
    try:
        return locale.getlocale()[0]
    except ValueError:
        return None


def detect_language(setting: str | None = None, system: str | None = None) -> str:
    """Reihenfolge: PYTLOCK_LANG, gespeicherte Einstellung, Systemsprache.
    Deutsch, wenn das System deutsch ist, sonst Englisch."""
    for cand in (os.environ.get("PYTLOCK_LANG"), setting):
        n = normalize(cand)
        if n:
            return n
    sys_code = system if system is not None else system_language()
    return "de" if normalize(sys_code) == "de" else "en"


def set_language(code: str) -> str:
    global _current
    n = normalize(code)
    if n is None:
        raise ValueError(f"unknown language: {code!r}")
    _current = n
    return n


def current_language() -> str:
    return _current


def catalog(code: str | None = None) -> ModuleType:
    return _CATALOGS[normalize(code) or _current]


def __getattr__(name: str):
    try:
        return getattr(_CATALOGS[_current], name)
    except AttributeError:
        raise AttributeError(f"pytlock.strings has no text {name!r}") from None
