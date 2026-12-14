"""Ablageordner für Belege, Serienlisten, Seriendateien und Kalender.

Diese Unterlagen nennen Originalnamen und Prüfsummen (der Beleg auf Wunsch
sogar das Kennwort) und gehören deshalb nie neben die Container oder in ein
Repository. Mit eingestelltem Ablageordner schlägt pytlock sie dort vor,
wahlweise in einem Unterordner je Kennzeichen (flach, eine Serie = gleicher
Namensanfang)."""
from __future__ import annotations

import re
from pathlib import Path

SERIES_SUFFIX = ".pytlock-serie"


def folder(settings, prefix: str | None) -> Path | None:
    """Zielordner (wird beim Schreiben angelegt) oder None ohne Ablageordner."""
    base = (settings.archive_dir or "").strip() if settings.archive_dir else ""
    if not base:
        return None
    p = Path(base).expanduser()
    if settings.archive_by_prefix:
        from .naming import normalize
        p = p / (normalize(prefix or "") or "ohne-kennzeichen")
    return p


def next_series_stem(where: Path, prefix: str | None) -> str:
    """<kennzeichen>-serie-NN mit der nächsten freien Nummer im Ordner."""
    from .naming import normalize
    base = (normalize(prefix or "") or "serie") + "-serie"
    pat = re.compile(rf"^{re.escape(base)}-(\d+)(?:[.-].*)?$")
    used = set()
    try:
        for n in Path(where).iterdir():
            m = pat.match(n.name)
            if m:
                used.add(int(m.group(1)))
    except OSError:
        pass
    n = 1
    while n in used:
        n += 1
    return f"{base}-{n:02d}"


def _in_git(p: Path) -> bool:
    p = Path(p).resolve()
    for d in [p, *p.parents]:
        if (d / ".git").exists():
            return True
    return False


def risk(path: Path, near: list[Path]) -> str | None:
    """Grund, warum hier keine Unterlagen liegen sollten, oder None."""
    from . import strings as S
    target = Path(path).expanduser().resolve().parent
    for d in near:
        try:
            if d and target == Path(d).expanduser().resolve():
                return S.ARC_RISK_NEAR.format(folder=target)
        except OSError:
            continue
    if _in_git(target):
        return S.ARC_RISK_GIT.format(folder=target)
    return None
