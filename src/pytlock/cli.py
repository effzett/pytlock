"""Kommandozeile: pytlock encrypt|decrypt|info."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import __version__, core, strings as S
from .config import Settings
from .drand import DrandError
from .tle import TleError, TleNotFound
from .tsa import TsaError


def parse_when(text: str) -> datetime:
    """ISO-8601 (ohne Zone = lokale Zeit) oder Dauer wie 30m, 12h, 7d."""
    units = {"m": 60, "h": 3600, "d": 86400}
    if text[-1:] in units and text[:-1].isdigit():
        # Dauer ab jetzt: Ausgangspunkt ist die lokale Uhr, die Prüfung „liegt in
        # der Zukunft“ erfolgt aber gegen drand.
        return datetime.now(timezone.utc) + timedelta(seconds=int(text[:-1]) * units[text[-1]])
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt


def _local(dt: datetime) -> str:
    return dt.astimezone().strftime("%d.%m.%Y %H:%M:%S %Z")


def encrypt_details(res: core.EncryptResult) -> str:
    """Zusatztext bei Ordnern: Inhalt, Weggelassenes, Portabilitätshinweise."""
    plan = res.plan
    if plan is None:
        return ""
    text = S.MSG_FOLDER_CONTENT.format(name=plan.top, files=plan.files, dirs=plan.dirs)
    if plan.skipped:
        text += S.MSG_SKIPPED.format(n=len(plan.skipped), items=S.fmt_items(plan.skipped))
    if plan.ignored:
        text += S.MSG_IGNORED.format(n=len(plan.ignored))
    if plan.warnings:
        text += S.MSG_PORTABILITY.format(n=len(plan.warnings), items=S.fmt_items(plan.warnings))
    return text


def decrypt_text(r: core.DecryptResult) -> str:
    x = r.extracted
    if x is None:
        return S.MSG_DONE_DECRYPT.format(output=r.output, size=r.size)
    text = S.MSG_DONE_DECRYPT_DIR.format(output=r.output, files=x.files, dirs=x.dirs,
                                         size=x.size)
    if x.renamed:
        text += S.MSG_RENAMED.format(n=len(x.renamed), items=S.fmt_items(x.renamed))
    if x.skipped:
        text += S.MSG_SKIPPED.format(n=len(x.skipped), items=S.fmt_items(x.skipped))
    return text


def _progress(phase: str, done: int, total: int) -> None:
    if total:
        print(f"\r{phase}: {100 * done // max(total, 1):3d} %", end="", file=sys.stderr)


def cmd_encrypt(a, st: Settings) -> int:
    target = parse_when(a.at)
    src = Path(a.file)
    fmt = a.format or ("html" if a.html else "pytlock")
    only_html = fmt == "html"
    if a.output:
        out = Path(a.output)
    else:
        # Vorschlag: neutraler Name, bei Gleichstand "(1)", "(2)" … – nie überschreiben
        out = core.unique_outputs(src.with_name(core.default_output_name(target, only_html)),
                                  with_html=fmt == "both")
    res = core.encrypt_file(src, out, target, drand=st.drand(), tle=st.tle(), tsas=st.tsas,
                            post=st.post, anchors=st.anchors, progress=_progress,
                            self_decrypting=only_html, overwrite=a.overwrite,
                            html_copy=core.html_sibling(out) if fmt == "both" else None)
    print(file=sys.stderr)
    first = min(res.stamps, key=lambda s: s.info.gen_time)
    print(S.MSG_DONE_ENCRYPT.format(output=res.output, unlock=_local(res.unlock_time),
                                    round=res.round, submitted=_local(first.info.gen_time),
                                    tsa=first.tsa_name) + encrypt_details(res))
    if res.html_output:
        print(S.MSG_ALSO.format(path=res.html_output).strip())
    if fmt != "pytlock":
        print(S.MSG_DONE_SFX.strip())
    print("\n" + S.MSG_SOURCE_WARNING)
    return 0


def cmd_info(a, st: Settings) -> int:
    info = core.inspect(Path(a.file))
    print(format_info(info))
    for e in info.stamp_errors:
        print(S.CLI_WARNING, e)
    return 0


def format_info(info: core.ContainerInfo) -> str:
    stamps = "; ".join(
        S.STAMP_OK.format(covers=s.covers, time=_local(s.info.gen_time), tsa=s.tsa_name,
                          chain=S.CHAIN_OK if s.info.chain_verified else S.CHAIN_NOK)
        for s in info.stamps) or S.UNKNOWN
    ok = {True: S.YES, False: S.NO, None: S.UNKNOWN}[info.payload_hash_ok]
    sub = _local(info.submission_time) if info.submission_time else S.UNKNOWN
    return S.INFO_TEMPLATE.format(unlock=_local(info.unlock_time), round=info.round,
                                  submitted=sub, stamps=stamps, payload_ok=ok)


def cmd_decrypt(a, st: Settings) -> int:
    out_dir = Path(a.dir) if a.dir else Path(a.file).parent
    try:
        r = core.decrypt_file(Path(a.file), out_dir, drand=st.drand(), tle=st.tle(),
                              progress=_progress)
    except core.NotYet as e:
        print(S.MSG_NOT_YET.format(unlock=_local(e.unlock_time),
                                   remaining=S.fmt_duration(e.remaining_seconds)))
        return 2
    print(file=sys.stderr)
    print(decrypt_text(r))
    return 0


def _preselect_language(argv: list[str]) -> None:
    """Sprache vor dem Aufbau der Hilfe festlegen: --lang, PYTLOCK_LANG,
    Einstellung, Systemsprache."""
    lang = None
    for i, a in enumerate(argv):
        if a == "--lang" and i + 1 < len(argv):
            lang = argv[i + 1]
        elif a.startswith("--lang="):
            lang = a.split("=", 1)[1]
    S.set_language(S.normalize(lang) or S.detect_language(Settings.saved_language()))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    _preselect_language(argv)
    p = argparse.ArgumentParser(prog="pytlock", description=S.APP_TITLE)
    p.add_argument("--lang", choices=sorted(S.LANGUAGES), help=S.CLI_LANG)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--lang", choices=sorted(S.LANGUAGES), help=S.CLI_LANG,
                        default=argparse.SUPPRESS)
    p.add_argument("--version", action="version", version=f"pytlock {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("encrypt", help=S.CLI_ENCRYPT, parents=[common])
    e.add_argument("file", help=S.CLI_FILE_OR_DIR)
    e.add_argument("--at", required=True, help=S.CLI_AT)
    e.add_argument("-o", "--output")
    e.add_argument("--overwrite", action="store_true", help=S.CLI_OVERWRITE)
    e.add_argument("--format", choices=["pytlock", "html", "both"], help=S.CLI_FORMAT)
    e.add_argument("--html", action="store_true", help=S.CLI_HTML)
    d = sub.add_parser("decrypt", help=S.CLI_DECRYPT, parents=[common])
    d.add_argument("file")
    d.add_argument("-d", "--dir", help=S.CLI_DIR)
    i = sub.add_parser("info", help=S.CLI_INFO, parents=[common])
    i.add_argument("file")
    a = p.parse_args(argv)
    st = Settings.load()
    try:
        return {"encrypt": cmd_encrypt, "decrypt": cmd_decrypt, "info": cmd_info}[a.cmd](a, st)
    except TleNotFound as exc:
        print(S.MSG_NO_TLE.format(detail=exc), file=sys.stderr)
    except DrandError as exc:
        print(S.MSG_NO_NETWORK.format(detail=exc), file=sys.stderr)
    except TsaError as exc:
        print(S.MSG_TSA.format(detail=exc), file=sys.stderr)
    except (core.PytlockError, TleError, OSError, ValueError) as exc:
        print(S.MSG_ERROR.format(detail=exc), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
