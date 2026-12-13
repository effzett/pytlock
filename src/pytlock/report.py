"""Einlieferungsbeleg und Serienliste als HTML (für den PDF-Druck über Qt).

Beide Dokumente sind für den Ersteller bestimmt: Sie nennen Originalnamen und
Prüfsummen, die bis zur Freigabe verborgen bleiben sollen. Das steht auch
deutlich auf jedem Blatt.
"""
from __future__ import annotations

import hashlib
import html
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from . import series as seriesmod
from . import strings as S
from .core import EncryptResult
from .drand import QUICKNET

CSS = """
body { font-family: sans-serif; font-size: 10pt; color: #1E2430; }
h1 { font-size: 16pt; margin: 0 0 2pt 0; }
p.sub { color: #5E6878; margin: 0 0 10pt 0; }
h2 { font-size: 11.5pt; margin: 14pt 0 4pt 0; }
table { border-collapse: collapse; width: 100%; }
td, th { padding: 3pt 5pt; vertical-align: top; text-align: left; }
table.kv td.k { color: #5E6878; width: 32%; }
table.grid th { background: #E6EAF0; border: 1px solid #C9D0DA; }
table.grid td { border: 1px solid #C9D0DA; }
.mono { font-family: monospace; font-size: 8.5pt; }
p.foot { color: #5E6878; font-size: 8.5pt; margin-top: 14pt; }
"""
SECRET_RED = "#8B0000"       # dunkelrot: Kennwort und Vertraulichkeitsvermerk


def _e(x) -> str:
    return html.escape(str(x), quote=True)


def _fmt(dt: datetime) -> str:
    """Ortszeit mit Zone und UTC – eindeutig auch für Leser in anderen Zonen."""
    loc = dt.astimezone()
    utc = dt.astimezone(timezone.utc)
    return (f"{S.WEEKDAYS[loc.weekday()]} {loc:%d.%m.%Y %H:%M:%S} {loc.tzname() or ''}"
            f" ({utc:%d.%m.%Y %H:%M:%S} UTC)")


def _size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    x, unit = float(n), "B"
    for unit in ("KB", "MB", "GB", "TB"):
        x /= 1024
        if x < 1024:
            break
    s = f"{x:.1f}"
    return (s.replace(".", ",") if S.current_language() == "de" else s) + f" {unit}"


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _secret(text: str) -> str:
    return (f'<span style="color:{SECRET_RED}; font-weight:bold; font-family:monospace">'
            f"{_e(text)}</span>")


def _pw_rows(protected: bool, hint: str | None, password: str | None) -> list[tuple[str, str]]:
    """Zeilen zum Kennwort: Schutz und Hinweis immer, das Kennwort nur auf Wunsch."""
    if not protected:
        return []
    state = S.RPT_PASSWORD_ON + (f" – {S.RPT_PASSWORD_HINT.format(hint=hint)}" if hint else "")
    rows = [(S.RPT_PASSWORD_STATE, _e(state))]
    if password:
        rows.append((f'<span style="color:{SECRET_RED}">{_e(S.RPT_PASSWORD)}</span>',
                     _secret(password)))
    return rows


def _kv(rows: list[tuple[str, str]], mono: set[int] = frozenset()) -> str:
    # Qt-Richtext beachtet Breiten und Abstände nur als HTML-Attribute
    out = ['<table class="kv" width="100%" cellpadding="3" cellspacing="0">']
    for i, (k, v) in enumerate(rows):
        cls = ' class="mono"' if i in mono else ""
        key = k if k.startswith("<span") else _e(k)
        out.append(f'<tr><td class="k" width="28%">{key}</td><td{cls}>{v}</td></tr>')
    out.append("</table>")
    return "".join(out)


def _page(title: str, sub: str, body: str, confidential: bool = False) -> str:
    now = datetime.now(timezone.utc)
    secret = (f'<p style="color:{SECRET_RED}; font-size:13pt; font-weight:bold; margin:0 0 6pt 0">'
              f"{_e(S.RPT_CONFIDENTIAL)}</p>" if confidential else "")
    return (f'<html><head><meta charset="utf-8"><style>{CSS}</style></head><body>'
            f"{secret}<h1>{_e(title)}</h1><p class=\"sub\">{_e(sub)}</p>"
            '<table width="100%" cellpadding="6" cellspacing="0" '
            'border="1" style="border-color:#A3301F; border-style:solid"><tr><td bgcolor="#FBEDEA">'
            f'<b>{_e(S.RPT_PRIVATE_HEAD)}</b> {_e(S.RPT_PRIVATE)}</td></tr></table>'
            f"{body}"
            f'<p class="foot">{_e(S.RPT_FOOT.format(version=__version__, when=_fmt(now)))}</p>'
            "</body></html>")


def receipt_html(res: EncryptResult, password: str | None = None) -> str:
    """Einlieferungsbeleg für einen Container (direkt nach dem Verschlüsseln).
    Mit password steht das Kennwort dunkelrot im Beleg (streng vertraulich)."""
    password = password if res.password else None
    kind = S.RPT_KIND_FOLDER if res.kind == "folder" else S.RPT_KIND_FILE
    src_rows = [
        (S.RPT_NAME, _e(res.name)),
        (S.RPT_PATH, _e(res.source or "")),
        (S.RPT_KIND, _e(kind)),
        (S.RPT_SIZE, _e(_size(res.plain_size))),
        (S.RPT_PLAIN_SHA, _e(res.plain_sha256)),
    ]
    if res.label:
        src_rows.insert(0, (S.RPT_LABEL, _e(res.label)))
    body = [f"<h2>{_e(S.RPT_H_SOURCE)}</h2>", _kv(src_rows, mono={len(src_rows) - 1})]
    if res.kind == "folder":
        body.append(f'<p class="sub">{_e(S.RPT_FOLDER_NOTE)}</p>')

    out_rows = []
    for o in res.outputs:
        o = Path(o)
        digest = file_sha256(o) if o.is_file() else S.UNKNOWN
        out_rows.append((S.RPT_FILE, f"{_e(o.name)}<br>"
                                     f'<span class="mono">SHA-256 {_e(digest)}</span>'))
    out_rows.append((S.RPT_FOLDER, _e(Path(res.output).parent)))
    body += [f"<h2>{_e(S.RPT_H_OUTPUT)}</h2>", _kv(out_rows)]

    lock_rows = [
        (S.RPT_UNLOCK, _e(_fmt(res.unlock_time))),
        (S.RPT_ROUND, _e(f"{res.round} (drand quicknet, {QUICKNET.chain_hash[:16]}…)")),
        (S.RPT_CIPHER_SHA, _e(res.payload_sha256)),
    ] + _pw_rows(res.password, res.password_hint, password)
    body += [f"<h2>{_e(S.RPT_H_LOCK)}</h2>", _kv(lock_rows, mono={2})]

    stamp_rows = []
    for s in res.stamps:
        what = S.RPT_COVERS_PAYLOAD if s.covers == "payload" else S.RPT_COVERS_COMMIT
        stamp_rows.append((what, _e(f"{_fmt(s.info.gen_time)} – {s.tsa_name} ({s.tsa_url})")))
    body += [f"<h2>{_e(S.RPT_H_STAMPS)}</h2>", _kv(stamp_rows),
             f'<p class="sub">{_e(S.RPT_VERIFY_HINT)}</p>']
    return _page(S.RPT_RECEIPT_TITLE, S.RPT_RECEIPT_SUB, "".join(body),
                 confidential=bool(password))


def series_html(ser: seriesmod.Series, password: str | None = None) -> str:
    """Zuordnungsliste einer Serie: Nr., Termin, Bezeichnung, Original, Ausgabe."""
    password = password if ser.password else None
    plan = ser.plan()
    head = "".join(f"<th>{_e(h)}</th>" for h in S.RPT_SERIES_COLS)
    rows = []
    for e in plan:
        res = ser.result_for(e.item.source) if e.done else None
        outs = "<br>".join(_e(o.name) for o in e.outputs)
        status = S.SER_STATUS_DONE if e.done else S.SER_STATUS_OPEN
        if res is not None and res.payload_sha256:
            status += f'<br><span class="mono">{_e(res.payload_sha256[:16])}…</span>'
        when = seriesmod.fmt_time(e.time) + (f" ({S.SER_PINNED})" if e.pinned else "")
        rows.append(f"<tr><td>{e.index}</td><td>{_e(when)}</td><td>{_e(e.item.label or '')}</td>"
                    f"<td>{_e(e.item.source.name)}</td><td>{outs}</td><td>{status}</td></tr>")
    rule = S.REPEAT_NAMES[ser.rule.repeat]
    if ser.rule.repeat != "once" and int(ser.rule.every) > 1:
        rule += f", {S.SER_LBL_EVERY} {ser.rule.every} {S.SER_UNITS[ser.rule.repeat]}"
    info = _kv([
        (S.RPT_SERIES_NAME, _e(ser.name)),
        (S.RPT_SERIES_FILE, _e(ser.path or "")),
        (S.RPT_SERIES_RULE, _e(f"{rule}, {S.RPT_FROM} {seriesmod.fmt_time(ser.rule.start)}")),
        (S.RPT_FOLDER, _e(ser.output_dir())),
    ] + _pw_rows(ser.password, ser.password_hint, password))
    body = (info + f"<h2>{_e(S.RPT_H_ITEMS.format(n=len(plan)))}</h2>"
            '<table class="grid" width="100%" cellpadding="4" cellspacing="0" border="1" '
            f'style="border-color:#C9D0DA; border-style:solid"><tr>{head}</tr>{"".join(rows)}</table>'
            f'<p class="sub">{_e(S.RPT_SERIES_NOTE)}</p>')
    return _page(S.RPT_SERIES_TITLE, S.RPT_SERIES_SUB.format(name=ser.name), body,
                 confidential=bool(password))


def receipt_name(output: Path) -> str:
    """Vorschlag für den Dateinamen des Belegs neben der Ausgabe."""
    n = Path(output).name
    for suf in (".tlock.html", ".pytlock"):
        if n.endswith(suf):
            n = n[: -len(suf)]
            break
    return n + S.RPT_RECEIPT_SUFFIX
