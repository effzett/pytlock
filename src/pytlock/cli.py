"""Kommandozeile: pytlock encrypt|decrypt|info."""
from __future__ import annotations

import argparse
import getpass
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import __version__, core, naming, prefixes, series as seriesmod, strings as S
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


PHASES = {"encrypt": "PH_ENCRYPT", "decrypt": "PH_DECRYPT", "timestamp": "PH_TIMESTAMP",
          "hash": "PH_HASH", "extract": "PH_EXTRACT"}
_last_len = 0


def _phase_text(phase: str) -> str:
    """Interner Phasenname -> Anzeige in der aktuellen Sprache (ohne „…“)."""
    key = PHASES.get(phase)
    return getattr(S, key).rstrip(" …") if key else phase


def _progress(phase: str, done: int, total: int, prefix: str = "") -> None:
    global _last_len
    if total:
        line = f"{prefix}{_phase_text(phase)}: {100 * done // max(total, 1):3d} %"
        # Rest einer längeren Vorgängerzeile überschreiben
        print("\r" + line.ljust(_last_len), end="", file=sys.stderr, flush=True)
        _last_len = len(line)


def _end_progress() -> None:
    """Fortschrittszeile abschließen (falls eine angefangen ist)."""
    global _last_len
    if _last_len:
        print(file=sys.stderr)
    _last_len = 0


def _notify(msg: str) -> None:
    """Hinweis während eines Vorgangs (z. B. TSA-Wechsel) auf eigener Zeile."""
    global _last_len
    print(("\n" if _last_len else "") + msg, file=sys.stderr, flush=True)
    _last_len = 0


def _oneline(msg: str) -> str:
    """Meldungen für Dialoge haben Leerzeilen; im Terminal stört das."""
    return " ".join(p.strip() for p in msg.split("\n\n") if p.strip())


def _read_password(a, *, confirm: bool) -> str:
    """Kennwort aus --password-file (erste Zeile) oder per verdeckter Abfrage.
    Nie als Klartext-Argument (stünde sonst in der Shell-History)."""
    if getattr(a, "password_file", None):
        with open(a.password_file, encoding="utf-8-sig") as fh:
            pw = fh.readline().rstrip("\r\n")
        if not pw:
            raise ValueError(S.PW_EMPTY)
        return pw
    if not sys.stdin.isatty():
        raise ValueError(S.PW_NO_TTY)
    pw = getpass.getpass(S.PW_PROMPT)
    if not pw:
        raise ValueError(S.PW_EMPTY)
    if confirm and getpass.getpass(S.PW_PROMPT_AGAIN) != pw:
        raise ValueError(S.PW_MISMATCH)
    return pw


def _check_prefix_password(a, st: Settings, prefix: str | None, password: str | None) -> None:
    """Prüfwert je Kennzeichen (wie in der Oberfläche); --no-password-check übergeht ihn."""
    if getattr(a, "no_password_check", False):
        return
    problem = prefixes.problem(st, prefix, password)
    if problem:
        raise ValueError(problem)
    e = prefixes.entry(st, prefix)
    if not password and st.bind_password and e and e.get("check") and e.get("check_on") is not False:
        raise ValueError(S.PFX_NO_PW_CLI.format(prefix=prefix))


def cmd_encrypt(a, st: Settings) -> int:
    target = parse_when(a.at)
    src = Path(a.file)
    fmt = a.format or ("html" if a.html else "pytlock")
    only_html = fmt == "html"
    if a.output:
        out = Path(a.output)
    else:
        # Vorschlag: neutraler Name bzw. <kennzeichen>-<nr>-<datum>; bei
        # Gleichstand "(1)", "(2)" … – nie überschreiben
        prefix = naming.normalize(a.prefix)
        if prefix:
            folder = src.resolve().parent
            name = naming.numbered_name(prefix, naming.next_number(folder, prefix), target,
                                        html=only_html,
                                        label=a.label if a.label_in_name else None)
        else:
            name = core.default_output_name(target, only_html,
                                            label=a.label if a.label_in_name else None)
        out = core.unique_outputs(src.with_name(name), with_html=fmt == "both")
    password = _read_password(a, confirm=True) if (a.password or a.password_file) else None
    pre = naming.normalize(a.prefix) or None
    hint = ((a.password_hint if a.password_hint is not None
             else (prefixes.hint_for(st, pre) or pre)) if password else None)
    _check_prefix_password(a, st, pre, password)
    res = core.encrypt_file(src, out, target, drand=st.drand(), tle=st.tle(), tsas=st.tsas,
                            post=st.post, anchors=st.anchors, progress=_progress, notify=_notify,
                            self_decrypting=only_html, overwrite=a.overwrite,
                            html_copy=core.html_sibling(out) if fmt == "both" else None,
                            label=a.label, password=password, password_hint=hint)
    _end_progress()
    if prefixes.remember(st, pre, password if res.password else None, res.password_hint):
        print(S.PFX_REMEMBERED.format(prefix=pre))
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


def _series_table(ser: seriesmod.Series) -> str:
    plan = ser.plan()
    if not plan:
        return S.SER_EMPTY
    marks = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    rows = [S.SER_HEADER.format(name=ser.name, count=len(plan),
                                first=seriesmod.fmt_time(plan[0].time),
                                last=seriesmod.fmt_time(max(e.time for e in plan)))]
    for e in plan:
        # gleiche Termine: gleicher Buchstabe; festgeheftete mit *
        mark = (f"[{marks[e.group % 26]}] " if e.group is not None else "    ")
        status = (S.SER_STATUS_DONE if e.done else S.SER_STATUS_OPEN)
        if e.pinned:
            status += f" ({S.SER_PINNED})"
        rows.append(S.SER_ROW.format(n=e.index, time=seriesmod.fmt_time(e.time), mark=mark,
                                     status=status, output=" + ".join(o.name for o in e.outputs),
                                     source=e.item.source.name
                                     + (f"  „{e.item.label}“" if e.item.label else "")))
    return "\n".join(rows)


def cmd_series(a, st: Settings) -> int:
    if a.series_cmd == "init":
        start = datetime.fromisoformat(a.start)
        if start.tzinfo is not None:
            start = start.astimezone().replace(tzinfo=None)
        ser = seriesmod.new(Path(a.file), start=start, sources=[Path(s) for s in a.sources],
                            repeat=a.repeat, every=a.every,
                            out_dir=Path(a.out) if a.out else None, fmt=a.format,
                            label=a.label, prefix=a.prefix, start_number=a.start_number,
                            password=a.password, password_hint=a.password_hint,
                            label_in_name=a.label_in_name)
        if ser.path.exists():
            print(S.SER_EXISTS.format(path=ser.path), file=sys.stderr)
            return 1
        missing = [i.source for i in ser.items if not i.source.exists()]
        if missing:
            print(S.SER_INIT_MISSING, file=sys.stderr)
            for m in missing:
                print("  " + str(m), file=sys.stderr)
            return 1
        ser.save()
        print(S.SER_SAVED.format(path=ser.path))
        print(_series_table(ser))
        return 0
    ser = seriesmod.Series.load(Path(a.file))
    plan = ser.plan()
    if a.series_cmd == "ics":
        out = Path(a.output) if a.output else seriesmod.ics_path(ser)
        seriesmod.write_ics(ser, out, plan)
        print(S.ICS_SAVED.format(path=out, n=len({e.time for e in plan})))
        return 0
    if a.series_cmd == "show":
        print(_series_table(ser))
        c = seriesmod.check(ser, plan, include_done=False)
        for n in c.notes:
            print(n)
        for e in c.errors:
            print(S.CLI_WARNING, e)
        return 0
    c = seriesmod.check(ser, plan, overwrite=a.overwrite, include_done=a.all)
    print(_series_table(ser))
    for n in c.notes:
        print(n)
    if c.errors:
        print(S.SER_NOT_STARTED, file=sys.stderr)
        for e in c.errors:
            print("  " + e, file=sys.stderr)
        return 1

    password = None
    if ser.password:
        if ser.password_hint:
            print(S.PW_HINT_SHOW.format(hint=ser.password_hint), file=sys.stderr)
        password = _read_password(a, confirm=True)
    _check_prefix_password(a, st, ser.prefix, password)

    def on_item(o: seriesmod.Outcome) -> None:
        if o.skipped:
            return
        _end_progress()
        if o.ok:
            print(S.SER_ITEM_OK.format(n=o.index, output=" + ".join(str(x) for x in o.outputs)))
        else:
            print(S.SER_ITEM_FAIL.format(n=o.index, error=o.error))

    outcomes = seriesmod.run(
        ser, drand=st.drand(), tle=st.tle(), tsas=st.tsas, post=st.post, anchors=st.anchors,
        progress=lambda n, ph, d, t: _progress(ph, d, t, prefix=S.SER_PROGRESS.format(n=n)),
        overwrite=a.overwrite, include_done=a.all, on_item=on_item, notify=_notify,
        password=password)
    ok = sum(1 for o in outcomes if o.ok and not o.skipped)
    failed = sum(1 for o in outcomes if not o.ok)
    skipped = sum(1 for o in outcomes if o.skipped)
    print(S.SER_SUMMARY.format(ok=ok, total=len(outcomes), failed=failed, skipped=skipped))
    if ok and prefixes.remember(st, ser.prefix, password, ser.password_hint):
        print(S.PFX_REMEMBERED.format(prefix=ser.prefix))
    print(S.SER_SAVED.format(path=ser.path))
    print("\n" + S.MSG_SOURCE_WARNING)
    return 1 if failed else 0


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
    label = info.meta.get("label")
    prefix = S.INFO_LABEL.format(label=label) if isinstance(label, str) and label else ""
    if info.password_required:
        prefix += (S.INFO_PASSWORD_HINT.format(hint=info.password_hint) if info.password_hint
                   else S.INFO_PASSWORD)
    return prefix + S.INFO_TEMPLATE.format(unlock=_local(info.unlock_time), round=info.round,
                                  submitted=sub, stamps=stamps, payload_ok=ok)


def cmd_decrypt(a, st: Settings) -> int:
    out_dir = Path(a.dir) if a.dir else Path(a.file).parent
    password = _read_password(a, confirm=False) if a.password_file else None
    tries = 0
    while True:
        try:
            r = core.decrypt_file(Path(a.file), out_dir, drand=st.drand(), tle=st.tle(),
                                  progress=_progress, password=password)
            break
        except core.NotYet as e:
            print(S.MSG_NOT_YET.format(unlock=_local(e.unlock_time),
                                       remaining=S.fmt_duration(e.remaining_seconds)))
            return 2
        except (core.PasswordRequired, core.WrongPasswordError) as e:
            _end_progress()
            tries += 1
            if a.password_file or tries > 3 or not sys.stdin.isatty():
                raise
            print(str(e) + (" " + S.PW_HINT_SHOW.format(hint=e.hint) if e.hint else ""),
                  file=sys.stderr)
            password = _read_password(a, confirm=False)
    _end_progress()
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
    e.add_argument("--label", help=S.CLI_LABEL)
    e.add_argument("--prefix", help=S.CLI_PREFIX)
    e.add_argument("--label-in-name", action="store_true", help=S.CLI_LABEL_IN_NAME)
    e.add_argument("--password", action="store_true", help=S.CLI_PASSWORD)
    e.add_argument("--password-file", help=S.CLI_PASSWORD_FILE)
    e.add_argument("--password-hint", help=S.CLI_PASSWORD_HINT)
    e.add_argument("--no-password-check", action="store_true", help=S.CLI_NO_PW_CHECK)
    d = sub.add_parser("decrypt", help=S.CLI_DECRYPT, parents=[common])
    d.add_argument("file")
    d.add_argument("-d", "--dir", help=S.CLI_DIR)
    d.add_argument("--password-file", help=S.CLI_PASSWORD_FILE)
    i = sub.add_parser("info", help=S.CLI_INFO, parents=[common])
    s = sub.add_parser("series", help=S.CLI_SERIES, parents=[common])
    ssub = s.add_subparsers(dest="series_cmd", required=True)
    si = ssub.add_parser("init", help=S.CLI_SERIES_INIT, parents=[common])
    si.add_argument("file", help=S.CLI_SERIES_FILE)
    si.add_argument("sources", nargs="+", help=S.CLI_SERIES_SOURCES)
    si.add_argument("--start", required=True, help=S.CLI_SERIES_START)
    si.add_argument("--repeat", choices=list(seriesmod.REPEATS), default="weekly",
                    help=S.CLI_SERIES_REPEAT)
    si.add_argument("--every", type=int, default=1, help=S.CLI_SERIES_EVERY)
    si.add_argument("--out", help=S.CLI_SERIES_OUT)
    si.add_argument("--format", choices=list(seriesmod.FORMATS), default="pytlock",
                    help=S.CLI_FORMAT)
    si.add_argument("--label", help=S.CLI_SERIES_LABEL)
    si.add_argument("--prefix", help=S.CLI_PREFIX)
    si.add_argument("--start-number", type=int, help=S.CLI_START_NUMBER)
    si.add_argument("--label-in-name", action="store_true", help=S.CLI_LABEL_IN_NAME)
    si.add_argument("--password", action="store_true", help=S.CLI_SERIES_PASSWORD)
    si.add_argument("--password-hint", help=S.CLI_PASSWORD_HINT)
    sv = ssub.add_parser("show", help=S.CLI_SERIES_SHOW, parents=[common])
    sv.add_argument("file", help=S.CLI_SERIES_FILE)
    sc = ssub.add_parser("ics", help=S.CLI_SERIES_ICS, parents=[common])
    sc.add_argument("file", help=S.CLI_SERIES_FILE)
    sc.add_argument("-o", "--output", help=S.CLI_ICS_OUT)
    sr = ssub.add_parser("run", help=S.CLI_SERIES_RUN, parents=[common])
    sr.add_argument("file", help=S.CLI_SERIES_FILE)
    sr.add_argument("--overwrite", action="store_true", help=S.CLI_OVERWRITE)
    sr.add_argument("--all", action="store_true", help=S.CLI_SERIES_ALL)
    sr.add_argument("--password-file", help=S.CLI_PASSWORD_FILE)
    sr.add_argument("--no-password-check", action="store_true", help=S.CLI_NO_PW_CHECK)
    i.add_argument("file")
    a = p.parse_args(argv)
    st = Settings.load()
    try:
        return {"encrypt": cmd_encrypt, "decrypt": cmd_decrypt, "info": cmd_info,
                "series": cmd_series}[a.cmd](a, st)
    except TleNotFound as exc:
        msg = S.MSG_NO_TLE.format(detail=exc)
    except DrandError as exc:
        msg = S.MSG_NO_NETWORK.format(detail=exc)
    except TsaError as exc:
        msg = S.MSG_TSA.format(detail=exc)
    except (core.PytlockError, TleError, OSError, ValueError) as exc:
        msg = S.MSG_ERROR.format(detail=exc)
    _end_progress()
    print(_oneline(msg), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
