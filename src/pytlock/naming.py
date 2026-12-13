"""Einheitliches Namensschema mit Kennzeichen: <kennzeichen>-<nr>-<JJJJMMTT>.

Das Kennzeichen (z. B. „fi-2026“) steht für einen Jahrgang o. Ä.; die Nummer
läuft je Kennzeichen und Ordner durch – egal ob Einzeldatei oder Serie. So
bleibt eine gemischte Sammlung in einem Repository übersichtlich, und am
Präfix ist erkennbar, was zusammengehört (später: welches Kennwort gilt).
Ohne Kennzeichen bleibt alles beim bisherigen Schema.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from . import sfx as sfxmod

SUFFIXES = (".pytlock", sfxmod.SUFFIX)


def normalize(prefix: str | None) -> str:
    """Kennzeichen in Dateinamen-Form (wie Seriennamen); leer bleibt leer."""
    from .series import slug          # spät importiert: series importiert core
    return slug(prefix or "")


def _pattern(prefix: str) -> re.Pattern:
    suf = "|".join(re.escape(s) for s in SUFFIXES)
    return re.compile(rf"^{re.escape(prefix)}-(\d+)-\d{{8}}(?:{suf})$")


def used_numbers(folder: Path, prefix: str) -> set[int]:
    """Nummern, die im Ordner für dieses Kennzeichen schon vergeben sind."""
    pat = _pattern(prefix)
    found: set[int] = set()
    try:
        names = [p.name for p in Path(folder).iterdir()]
    except OSError:
        return found
    for n in names:
        m = pat.match(n)
        if m:
            found.add(int(m.group(1)))
    return found


def next_number(folder: Path, prefix: str) -> int:
    """Nächste freie Nummer: eins über der höchsten vergebenen."""
    used = used_numbers(folder, prefix)
    return max(used) + 1 if used else 1


def numbered_name(prefix: str, number: int, when: datetime, *, html: bool = False,
                  width: int = 2) -> str:
    """<kennzeichen>-<nr>-<JJJJMMTT> mit dem Datum der Freigabe in Ortszeit."""
    local = when.astimezone() if when.tzinfo is not None else when
    suffix = sfxmod.SUFFIX if html else ".pytlock"
    return f"{prefix}-{number:0{width}d}-{local:%Y%m%d}{suffix}"
