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
    # optional: -<bezeichnung> nach dem Datum (ab 0.7.2)
    return re.compile(rf"^{re.escape(prefix)}-(\d+)-\d{{8}}(?:-[^/\\]+?)?(?:{suf})$")


LABEL_MAX = 40


def label_part(label: str | None) -> str:
    """Bezeichnung als Namensteil: klein, nur ASCII [a-z0-9_-] (Umlaute als ae,
    oe, ue, ss – sicher für Git und alle Dateisysteme), höchstens LABEL_MAX
    Zeichen; leer, wenn nichts Brauchbares übrig bleibt."""
    if not label:
        return ""
    import unicodedata
    s = label.strip().lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    # übrige Akzente entfernen, dann nur ASCII-Buchstaben, Ziffern, - und _
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-z0-9_]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-_")[:LABEL_MAX]
    return s.strip("-_")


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
                  width: int = 2, label: str | None = None) -> str:
    """<kennzeichen>-<nr>-<JJJJMMTT>[-<bezeichnung>] mit dem Datum der Freigabe
    in Ortszeit."""
    local = when.astimezone() if when.tzinfo is not None else when
    suffix = sfxmod.SUFFIX if html else ".pytlock"
    lp = label_part(label)
    return f"{prefix}-{number:0{width}d}-{local:%Y%m%d}{'-' + lp if lp else ''}{suffix}"
