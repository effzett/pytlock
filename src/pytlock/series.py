"""Serien: mehrere Dateien oder Ordner mit Freigabeterminen nach einer Regel.

Eine Serie besteht aus
- einer Regel: erster Termin (Ortszeit) und Wiederholung (täglich, werktags,
  wöchentlich, monatlich) im Abstand ``every``,
- einer geordneten Liste von Quellen; Nr. k bekommt den k-ten Termin der
  Regel, es sei denn, ihr Termin ist festgeheftet (``pinned``). Ein
  festgehefteter Termin belegt trotzdem seinen Platz: Wird Nr. 4 verschoben,
  bleibt Nr. 5 auf dem regulären Termin,
- einem Ausgabeordner und dem Format (pytlock, html oder beide),
- der Zuordnung Ausgabe ↔ Original ↔ Termin ↔ SHA-256 für jede fertige
  Datei. Sie wird nach jeder Datei sofort gespeichert; ein erneuter Lauf
  überspringt fertige Dateien (Fortsetzen nach Fehlern oder Abbruch).

Termine werden in Ortszeit gerechnet, damit „dienstags 8 Uhr“ auch über die
Sommerzeitumstellung 8 Uhr bleibt. Ob ein Termin in der Vergangenheit liegt,
prüft die Planung nur als Hinweis an der lokalen Uhr; maßgeblich bleibt die
Prüfung gegen drand beim Verschlüsseln (core.TargetInPast).

Seriendatei (.pytlock-serie, UTF-8-JSON): Pfade relativ zur Seriendatei,
wenn möglich – so lässt sich ein ganzer Kursordner verschieben.
"""
from __future__ import annotations

import calendar
import json
import os
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from . import core
from . import folder as foldermod
from . import sfx as sfxmod
from . import strings as S
from .tle import Cancelled

SUFFIX = ".pytlock-serie"
FORMAT_NAME = "pytlock-serie"
FORMAT_VERSION = 1
REPEATS = ("daily", "workdays", "weekly", "monthly", "once")   # once: alle zum selben Termin
FORMATS = ("pytlock", "html", "both")


class SeriesError(core.PytlockError):
    pass


# --------------------------------------------------------------------------
# Regel
# --------------------------------------------------------------------------

def _add_months(d: datetime, months: int) -> datetime:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    day = min(d.day, calendar.monthrange(year, month)[1])   # 31. -> Monatsletzter
    return d.replace(year=year, month=month, day=day)


def _next_workday(d: datetime) -> datetime:
    while d.weekday() >= 5:          # Sa=5, So=6
        d += timedelta(days=1)
    return d


@dataclass
class Rule:
    start: datetime            # ohne Zeitzone = Ortszeit
    repeat: str = "weekly"
    every: int = 1

    def check(self) -> None:
        if self.repeat not in REPEATS:
            raise SeriesError(S.SER_BAD_RULE.format(repeat=self.repeat))
        if self.repeat != "once" and int(self.every) < 1:
            raise SeriesError(S.SER_BAD_EVERY.format(every=self.every))

    def occurrences(self, n: int) -> list[datetime]:
        """Die ersten n Termine als naive Ortszeit."""
        self.check()
        start = self.start.replace(tzinfo=None, second=0, microsecond=0)
        k = int(self.every)
        out: list[datetime] = []
        if self.repeat == "once":
            return [start] * n
        if self.repeat == "workdays":
            d = _next_workday(start)
            for _ in range(n):
                out.append(d)
                for _ in range(k):
                    d = _next_workday(d + timedelta(days=1))
            return out
        for i in range(n):
            if self.repeat == "daily":
                out.append(start + timedelta(days=i * k))
            elif self.repeat == "weekly":
                out.append(start + timedelta(weeks=i * k))
            else:
                out.append(_add_months(start, i * k))
        return out


def local(naive: datetime) -> datetime:
    """Naive Ortszeit -> zeitzonenbehaftet (Sommerzeit nach den Regeln des Systems)."""
    return naive.astimezone() if naive.tzinfo is None else naive


# --------------------------------------------------------------------------
# Serie und Seriendatei
# --------------------------------------------------------------------------

@dataclass
class Item:
    source: Path
    label: str | None = None
    pinned: datetime | None = None      # naive Ortszeit


@dataclass
class Result:
    source: Path
    outputs: list[Path]
    time_utc: str
    round: int
    payload_sha256: str
    created_utc: str


@dataclass
class Series:
    rule: Rule
    items: list[Item] = field(default_factory=list)
    out_dir: Path | None = None          # None = Ordner der Seriendatei
    fmt: str = "pytlock"
    results: list[Result] = field(default_factory=list)
    path: Path | None = None             # Ort der Seriendatei
    prefix: str | None = None            # Kennzeichen: Namen <kennzeichen>-<nr>-<datum>
    start: int = 1                       # erste Nummer bei Kennzeichen (fest gespeichert)
    password: bool = False               # mit Kennwort (das Kennwort selbst nie gespeichert)
    password_hint: str | None = None     # öffentlicher Hinweis
    label_in_name: bool = False          # Bezeichnung jeder Zeile im Dateinamen

    @property
    def name(self) -> str:
        """Serienname = Dateiname der Seriendatei ohne Endung."""
        if self.path is None:
            return S.SER_DEFAULT_NAME
        n = self.path.name
        return n[: -len(SUFFIX)] if n.endswith(SUFFIX) else self.path.stem

    # --- Laden/Speichern ---------------------------------------------------

    @classmethod
    def load(cls, path: Path) -> "Series":
        path = Path(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise SeriesError(S.SER_BAD_FILE.format(detail=exc)) from exc
        if not isinstance(data, dict) or data.get("format") != FORMAT_NAME:
            raise SeriesError(S.SER_BAD_FILE.format(detail=path))
        if data.get("version") != FORMAT_VERSION:
            raise SeriesError(S.SER_VERSION.format(version=data.get("version")))
        base = path.parent
        try:
            r = data["rule"]
            rule = Rule(datetime.fromisoformat(r["start"]), r.get("repeat", "weekly"),
                        int(r.get("every", 1)))
            rule.check()
            items = [Item(_abs(base, it["source"]), it.get("label") or None,
                          datetime.fromisoformat(it["pinned"]) if it.get("pinned") else None)
                     for it in data.get("items", [])]
            results = [Result(_abs(base, x["source"]), [_abs(base, o) for o in x["outputs"]],
                              x["time_utc"], int(x["round"]), x["payload_sha256"],
                              x["created_utc"])
                       for x in data.get("results", [])]
            out = data.get("output", {})
            fmt = out.get("format", "pytlock")
            label_in_name = bool(out.get("label_in_name", False))
            if fmt not in FORMATS:
                raise ValueError(fmt)
        except (KeyError, TypeError, ValueError) as exc:
            raise SeriesError(S.SER_BAD_FILE.format(detail=exc)) from exc
        naming = data.get("naming") or {}
        try:
            prefix = (str(naming["prefix"]) or None) if naming.get("prefix") else None
            start_no = int(naming.get("start", 1))
            if start_no < 1:
                raise ValueError(start_no)
        except (TypeError, ValueError) as exc:
            raise SeriesError(S.SER_BAD_FILE.format(detail=exc)) from exc
        pw = data.get("password")
        if pw is not None and not isinstance(pw, dict):
            raise SeriesError(S.SER_BAD_FILE.format(detail="password"))
        return cls(prefix=prefix, start=start_no, rule=rule, label_in_name=label_in_name,
                   password=pw is not None,
                   password_hint=(str(pw.get("hint") or "").strip() or None) if pw else None, items=items,
                   out_dir=_abs(base, out["dir"]) if out.get("dir") else None,
                   fmt=fmt, results=results, path=path)

    def to_json(self, path: Path) -> dict:
        base = Path(path).parent
        return {
            "format": FORMAT_NAME,
            "version": FORMAT_VERSION,
            "rule": {"start": self.rule.start.replace(tzinfo=None).isoformat(timespec="minutes"),
                     "repeat": self.rule.repeat, "every": int(self.rule.every)},
            "items": [{"source": _rel(base, it.source),
                       **({"label": it.label} if it.label else {}),
                       **({"pinned": it.pinned.replace(tzinfo=None).isoformat(timespec="minutes")}
                          if it.pinned else {})}
                      for it in self.items],
            **({"naming": {"prefix": self.prefix, "start": int(self.start)}}
               if self.prefix else {}),
            **({"password": {**({"hint": self.password_hint} if self.password_hint else {})}}
               if self.password else {}),
            "output": {**({"dir": _rel(base, self.out_dir)} if self.out_dir else {}),
                       **({"label_in_name": True} if self.label_in_name else {}),
                       "format": self.fmt},
            "results": [{"source": _rel(base, r.source),
                         "outputs": [_rel(base, o) for o in r.outputs],
                         "time_utc": r.time_utc, "round": r.round,
                         "payload_sha256": r.payload_sha256, "created_utc": r.created_utc}
                        for r in self.results],
        }

    def save(self, path: Path | None = None) -> Path:
        path = Path(path or self.path)
        data = json.dumps(self.to_json(path), indent=2, ensure_ascii=False) + "\n"
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(data, encoding="utf-8")
        os.replace(tmp, path)
        self.path = path
        return path

    # --- Plan --------------------------------------------------------------

    def output_dir(self) -> Path:
        if self.out_dir is not None:
            return self.out_dir
        if self.path is not None:
            return self.path.parent
        return Path.cwd()

    def result_for(self, source: Path) -> Result | None:
        key = _key(source)
        for r in self.results:
            if _key(r.source) == key:
                return r
        return None

    def plan(self) -> list["PlanEntry"]:
        times = self.rule.occurrences(len(self.items))
        if self.prefix:
            # Kennzeichen: Nummern laufen ab start, passend zu Einzeldateien
            first = int(self.start)
            base = slug(self.prefix)
        else:
            first = 1
            base = slug(self.name) or slug(S.SER_DEFAULT_NAME)
        width = max(2, len(str(first + len(self.items) - 1)))
        entries: list[PlanEntry] = []
        for i, (it, t) in enumerate(zip(self.items, times), start=1):
            when = it.pinned.replace(tzinfo=None) if it.pinned else t
            res = self.result_for(it.source)
            done = res is not None and all(o.exists() for o in res.outputs)
            if done:
                outputs = list(res.outputs)
            else:
                from .naming import label_part
                lp = label_part(it.label) if self.label_in_name else ""
                primary = self.output_dir() / (
                    f"{base}-{first + i - 1:0{width}d}-{when:%Y%m%d}"
                    + (f"-{lp}" if lp else "")
                    + (".tlock.html" if self.fmt == "html" else ".pytlock"))
                outputs = [primary] + ([core.html_sibling(primary)] if self.fmt == "both" else [])
            entries.append(PlanEntry(i, it, when, it.pinned is not None, outputs, done))
        # gleiche Termine gruppieren (nur mehrfach vorkommende bekommen eine
        # Gruppe). Bei „einmalig“ ist der gemeinsame Termin gewollt – keine Gruppen.
        groups: dict[datetime, list[PlanEntry]] = {}
        for e in entries if self.rule.repeat != "once" else []:
            groups.setdefault(e.time, []).append(e)
        gid = 0
        for t in sorted(groups):
            if len(groups[t]) > 1:
                for e in groups[t]:
                    e.group = gid
                gid += 1
        return entries


@dataclass
class PlanEntry:
    index: int
    item: Item
    time: datetime              # naive Ortszeit
    pinned: bool
    outputs: list[Path]
    done: bool
    group: int | None = None    # gleiche Termine -> gleiche Gruppe

    @property
    def time_local(self) -> datetime:
        return local(self.time)


@dataclass
class Check:
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def check(series: Series, plan: list[PlanEntry] | None = None, *, now: datetime | None = None,
          overwrite: bool = False, include_done: bool = False) -> Check:
    """Prüfung vor dem Start. errors verhindern den Start, notes sind Hinweise."""
    plan = plan if plan is not None else series.plan()
    c = Check()
    if not plan:
        c.errors.append(S.SER_EMPTY)
        return c
    now = now or datetime.now(timezone.utc)
    if not series.output_dir().is_dir():
        c.errors.append(S.SER_OUTDIR.format(path=series.output_dir()))
    todo = [e for e in plan if include_done or not e.done]
    for e in todo:
        if not e.item.source.exists():
            c.errors.append(S.SER_MISSING.format(n=e.index, path=e.item.source))
        elif series.fmt in ("html", "both") and _too_big_for_html(e.item.source):
            c.errors.append(S.SER_TOO_BIG_HTML.format(
                n=e.index, max_mb=sfxmod.MAX_SOURCE_SIZE // 1048576))
        if e.time_local <= now:
            c.errors.append(S.SER_PAST.format(n=e.index, time=fmt_time(e.time)))
        if not overwrite and not e.done:
            for o in e.outputs:
                if o.exists():
                    c.errors.append(S.SER_OUT_EXISTS.format(n=e.index, path=o))
    groups = {e.group for e in plan if e.group is not None}
    if groups:
        c.notes.append(S.SER_DUPLICATES.format(n=len(groups)))
    done = sum(1 for e in plan if e.done)
    if done and not include_done:
        c.notes.append(S.SER_DONE_BEFORE.format(n=done))
    return c


def _too_big_for_html(src: Path) -> bool:
    """Passt die Quelle nicht in eine selbstentschlüsselnde Datei? Ordner werden
    nur bis zur Grenze gezählt."""
    try:
        if src.is_file():
            return src.stat().st_size > sfxmod.MAX_SOURCE_SIZE
        if src.is_dir():
            return foldermod.quick_size(src, sfxmod.MAX_SOURCE_SIZE) > sfxmod.MAX_SOURCE_SIZE
    except OSError:
        return False
    return False


# --------------------------------------------------------------------------
# Ablauf
# --------------------------------------------------------------------------

@dataclass
class Outcome:
    index: int
    ok: bool
    skipped: bool = False
    outputs: list[Path] = field(default_factory=list)
    error: str | None = None


ItemProgress = Callable[[int, str, int, int], None]   # (Nr., Phase, erledigt, gesamt)


def run(series: Series, *, drand, tle, tsas=None, post=None, anchors=None,
        progress: ItemProgress | None = None, cancel: threading.Event | None = None,
        overwrite: bool = False, include_done: bool = False,
        on_item: Callable[[Outcome], None] | None = None,
        notify: Callable[[str], None] | None = None,
        password: str | None = None) -> list[Outcome]:
    """Verschlüsselt alle offenen Einträge der Reihe nach (Zeitstempel nicht
    parallel, um die TSA nicht zu fluten). Ein Fehler bei einer Datei hält die
    übrigen nicht auf. Nach jeder fertigen Datei wird die Seriendatei
    gespeichert. Ein Abbruch (cancel) beendet die Serie nach dem Speichern."""
    if series.password and not password:
        raise SeriesError(S.SER_PASSWORD_MISSING)
    plan = series.plan()
    outcomes: list[Outcome] = []
    kw = {} if post is None else {"post": post}
    if series.password:
        kw.update(password=password, password_hint=series.password_hint)
    for e in plan:
        if e.done and not include_done:
            o = Outcome(e.index, True, skipped=True, outputs=e.outputs)
            outcomes.append(o)
            if on_item:
                on_item(o)
            continue
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        primary = e.outputs[0]
        html_copy = e.outputs[1] if len(e.outputs) > 1 else None
        try:
            res = core.encrypt_file(
                e.item.source, primary, e.time_local, drand=drand, tle=tle, tsas=tsas,
                anchors=anchors, cancel=cancel,
                progress=(lambda ph, d, t, n=e.index: progress(n, ph, d, t)) if progress else None,
                self_decrypting=series.fmt == "html", overwrite=overwrite or e.done,
                html_copy=html_copy, label=e.item.label, notify=notify, **kw)
        except Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 – Fehler je Datei melden, weitermachen
            o = Outcome(e.index, False, error=f"{exc}" or type(exc).__name__)
        else:
            _record(series, e, res)
            if series.path is not None:
                series.save()
            o = Outcome(e.index, True, outputs=res.outputs)
        outcomes.append(o)
        if on_item:
            on_item(o)
    return outcomes


def _record(series: Series, e: PlanEntry, res: core.EncryptResult) -> None:
    key = _key(e.item.source)
    series.results = [r for r in series.results if _key(r.source) != key]
    payload = ""
    try:
        info = core.inspect(res.output, check_payload_hash=False)
        payload = info.meta["payload"]["sha256"]
    except core.PytlockError:
        pass
    series.results.append(Result(
        source=e.item.source, outputs=list(res.outputs),
        time_utc=e.time_local.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        round=res.round, payload_sha256=payload,
        created_utc=datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    ))


# --------------------------------------------------------------------------
# Hilfen
# --------------------------------------------------------------------------

def source_name(p: Path) -> str:
    """Name für {name}: Datei ohne Endung, Ordner wie er heißt."""
    p = Path(p)
    return p.name if p.is_dir() or not p.suffix else p.stem


def expand_label(tpl: str | None, n: int, source: Path) -> str | None:
    """Bezeichnungs-Vorlage füllen: {n} = Nummer, {name} = Dateiname ohne Endung."""
    if not tpl:
        return None
    out = tpl.replace("{n}", str(n)).replace("{name}", source_name(source)).strip()
    return out[:200] or None


def new(path: Path, *, start: datetime, sources: list[Path], repeat: str = "weekly",
        every: int = 1, out_dir: Path | None = None,
        fmt: str = "pytlock", label: str | None = None, prefix: str | None = None,
        start_number: int | None = None, password: bool = False,
        password_hint: str | None = None, label_in_name: bool = False) -> Series:
    """Neue Serie. label darf {n} (Nummer) und {name} (Dateiname ohne Endung)
    enthalten.
    Mit Kennzeichen beginnt die Nummerierung ohne start_number bei der nächsten
    freien Nummer im Ausgabeordner."""
    path = Path(path)
    if not path.name.endswith(SUFFIX):
        path = path.with_name(path.name + SUFFIX)
    rule = Rule(start.replace(tzinfo=None), repeat, int(every))
    rule.check()
    if fmt not in FORMATS:
        raise SeriesError(S.SER_BAD_FILE.format(detail=fmt))
    items = [Item(Path(os.path.abspath(s)), expand_label(label, i, Path(s)))
             for i, s in enumerate(sources, start=1)]
    out = Path(os.path.abspath(out_dir)) if out_dir else None
    pre = slug(prefix) if prefix and prefix.strip() else None
    if pre and start_number is None:
        from . import naming
        start_number = naming.next_number(out or path.parent, pre)
    return Series(rule=rule, items=items,
                  out_dir=out, fmt=fmt, path=path, prefix=pre,
                  start=int(start_number or 1), password=password,
                  password_hint=((password_hint or "").strip() or pre) if password else None,
                  label_in_name=label_in_name)


def slug(name: str) -> str:
    """Dateinamen-Anteil aus dem Seriennamen: Kleinbuchstaben, Bindestriche,
    auf allen Systemen gültig."""
    s = foldermod.sanitize_component(name.strip(), "windows").lower()
    # nur Buchstaben, Ziffern, . _ - (kein &, #, ' … – stört in Shell, URL, Mail)
    s = re.sub(r"[^\w.-]+", "-", s)
    s = re.sub(r"[\s_]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-.")
    return s[:60]


def fmt_time(naive: datetime) -> str:
    """Wochentag in der Sprache der Oberfläche (nicht der C-Locale)."""
    t = local(naive)
    return f"{S.WEEKDAYS[t.weekday()]} {t:%d.%m.%Y %H:%M}"


def _key(p: Path) -> str:
    return os.path.normcase(os.path.abspath(str(p)))


def _abs(base: Path, p: str) -> Path:
    q = Path(p).expanduser()
    return Path(os.path.normpath(q if q.is_absolute() else base / q))


def _rel(base: Path, p: Path) -> str:
    try:
        rel = os.path.relpath(str(p), str(base))
    except ValueError:          # anderes Laufwerk (Windows)
        return str(p)
    return Path(rel).as_posix()


# --------------------------------------------------------------------------
# Kalender (.ics, RFC 5545)
# --------------------------------------------------------------------------

def _ics_escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def _ics_fold(line: str) -> str:
    """Zeilen über 75 Byte falten (UTF-8-Zeichen nicht zerteilen)."""
    out, cur = [], b""
    for ch in line:
        b = ch.encode("utf-8")
        if len(cur) + len(b) > (75 if not out else 74):
            out.append(cur.decode("utf-8"))
            cur = b""
        cur += b
    out.append(cur.decode("utf-8"))
    return "\r\n ".join(out)


def _ics_time(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def to_ics(series: Series, plan: list["PlanEntry"] | None = None,
           now: datetime | None = None) -> str:
    """Ein Kalendertermin je Freigabezeitpunkt. Titel neutral: Serienname und
    Bezeichnung bzw. Nummer – nie der Originalname, der bis zur Freigabe
    verborgen sein soll."""
    from . import __version__
    plan = plan if plan is not None else series.plan()
    stamp = _ics_time(now or datetime.now(timezone.utc))
    base = re.sub(r"[^A-Za-z0-9.-]+", "-", slug(series.name) or "serie").strip("-") or "serie"
    by_time: dict[datetime, list[PlanEntry]] = {}
    for e in plan:
        by_time.setdefault(e.time, []).append(e)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
             f"PRODID:-//pytlock//pytlock {__version__}//{S.current_language().upper()}",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             f"X-WR-CALNAME:{_ics_escape(series.name)}"]
    for t in sorted(by_time):
        es = by_time[t]
        start = local(t)
        names = [e.item.label or S.SER_PROGRESS.format(n=e.index).rstrip(": ") for e in es]
        files = "\n".join(o.name for e in es for o in e.outputs)
        lines += [
            "BEGIN:VEVENT",
            f"UID:{base}-{start:%Y%m%dT%H%M}-{es[0].index}@pytlock",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{_ics_time(start)}",
            f"DTEND:{_ics_time(start + timedelta(minutes=15))}",
            f"SUMMARY:{_ics_escape(S.ICS_SUMMARY.format(name=series.name, items=', '.join(names)))}",
            f"DESCRIPTION:{_ics_escape(S.ICS_DESCRIPTION.format(files=files))}",
            "TRANSP:TRANSPARENT",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "".join(_ics_fold(x) + "\r\n" for x in lines)


def ics_path(series: Series) -> Path:
    """Vorschlag: neben der Seriendatei, gleicher Name mit .ics."""
    if series.path is not None:
        n = series.path.name
        stem = n[: -len(SUFFIX)] if n.endswith(SUFFIX) else series.path.stem
        return series.path.with_name(stem + ".ics")
    return series.output_dir() / ((slug(series.name) or "serie") + ".ics")


def write_ics(series: Series, path: Path, plan: list["PlanEntry"] | None = None) -> Path:
    path = Path(path)
    data = to_ics(series, plan).encode("utf-8")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return path
