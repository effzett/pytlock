"""Serien: Terminregel, Seriendatei, Plan, Prüfung, Ablauf, Kommandozeile."""
import json
import os
import shutil
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import FakeDrand
from pytlock import core
from pytlock import series as ser
from pytlock.drand import QUICKNET


def _now_round():
    return QUICKNET.round_at(datetime.now(timezone.utc))


def _future_start(days=1):
    t = datetime.now() + timedelta(days=days)
    return t.replace(hour=8, minute=0, second=0, microsecond=0)


def _sources(tmp_path, n, prefix="Lösung"):
    d = tmp_path / "quellen"
    d.mkdir(exist_ok=True)
    out = []
    for i in range(1, n + 1):
        p = d / f"{prefix} {i:02d}.txt"
        p.write_text(f"Inhalt {i}")
        out.append(p)
    return out


# --------------------------------------------------------------------------
# Regel
# --------------------------------------------------------------------------

def test_weekly_and_every():
    r = ser.Rule(datetime(2027, 1, 12, 8, 0), "weekly", 1)
    assert [d.day for d in r.occurrences(3)] == [12, 19, 26]
    r = ser.Rule(datetime(2027, 1, 12, 8, 0), "weekly", 2)
    assert [d.date() for d in r.occurrences(3)] == [
        datetime(2027, 1, 12).date(), datetime(2027, 1, 26).date(), datetime(2027, 2, 9).date()]


def test_daily_every_three():
    r = ser.Rule(datetime(2027, 3, 1, 9, 30), "daily", 3)
    assert [d.day for d in r.occurrences(4)] == [1, 4, 7, 10]
    assert all(d.hour == 9 and d.minute == 30 for d in r.occurrences(4))


def test_monthly_clamps_to_last_day_and_returns():
    r = ser.Rule(datetime(2027, 1, 31, 8, 0), "monthly", 1)
    days = [(d.month, d.day) for d in r.occurrences(4)]
    assert days == [(1, 31), (2, 28), (3, 31), (4, 30)]
    leap = ser.Rule(datetime(2028, 1, 31, 8, 0), "monthly", 1).occurrences(2)
    assert (leap[1].month, leap[1].day) == (2, 29)


def test_monthly_across_year():
    r = ser.Rule(datetime(2027, 11, 15, 8, 0), "monthly", 2)
    assert [(d.year, d.month) for d in r.occurrences(3)] == [(2027, 11), (2028, 1), (2028, 3)]


def test_workdays_skip_weekend():
    # Freitag, 15.1.2027
    r = ser.Rule(datetime(2027, 1, 15, 8, 0), "workdays", 1)
    assert [d.strftime("%a %d") for d in r.occurrences(4)] == ["Fri 15", "Mon 18", "Tue 19", "Wed 20"]
    # Start am Samstag -> erster Termin Montag
    r = ser.Rule(datetime(2027, 1, 16, 8, 0), "workdays", 1)
    assert r.occurrences(1)[0].day == 18
    # jeden zweiten Werktag
    r = ser.Rule(datetime(2027, 1, 14, 8, 0), "workdays", 2)
    assert [d.day for d in r.occurrences(3)] == [14, 18, 20]


@pytest.mark.parametrize("repeat,every", [("hourly", 1), ("weekly", 0)])
def test_bad_rule(repeat, every):
    with pytest.raises(ser.SeriesError):
        ser.Rule(datetime(2027, 1, 1), repeat, every).occurrences(1)


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="TZ umstellen nur unter POSIX")
def test_wall_clock_kept_across_dst(monkeypatch):
    monkeypatch.setenv("TZ", "Europe/Berlin")
    time.tzset()
    try:
        r = ser.Rule(datetime(2027, 3, 23, 8, 0), "weekly", 1)   # Umstellung 28.3.
        a, b = [ser.local(d) for d in r.occurrences(2)]
        assert a.hour == b.hour == 8
        assert a.utcoffset() == timedelta(hours=1) and b.utcoffset() == timedelta(hours=2)
    finally:
        monkeypatch.delenv("TZ")
        time.tzset()


# --------------------------------------------------------------------------
# Plan
# --------------------------------------------------------------------------

def test_plan_names_pins_and_groups(tmp_path):
    srcs = _sources(tmp_path, 5)
    s = ser.new(tmp_path / "Kurs C 2027", start=datetime(2027, 1, 12, 8, 0), sources=srcs)
    assert s.path.name == "Kurs C 2027.pytlock-serie"
    s.items[3].pinned = datetime(2027, 2, 3, 10, 0)          # Nr. 4 verschoben
    s.items[4].pinned = datetime(2027, 1, 26, 8, 0)          # Nr. 5 auf den Termin von Nr. 3
    plan = s.plan()
    assert [e.time.day for e in plan] == [12, 19, 26, 3, 26]
    assert plan[3].pinned and not plan[2].pinned
    assert plan[0].outputs[0].name == "kurs-c-2027-01-20270112.pytlock"
    assert plan[3].outputs[0].name == "kurs-c-2027-04-20270203.pytlock"
    # gleicher Termin -> gleiche Gruppe, Einzeltermine ohne Gruppe
    assert plan[2].group is not None and plan[2].group == plan[4].group
    assert plan[0].group is None and plan[3].group is None


def test_plan_both_formats_and_width(tmp_path):
    srcs = _sources(tmp_path, 12)
    s = ser.new(tmp_path / "x", start=datetime(2027, 1, 1, 8), sources=srcs, fmt="both",
                repeat="daily")
    plan = s.plan()
    assert [o.name for o in plan[0].outputs] == ["x-01-20270101.pytlock", "x-01-20270101.tlock.html"]
    s2 = ser.new(tmp_path / "y", start=datetime(2027, 1, 1, 8), sources=srcs * 9, repeat="daily")
    assert s2.plan()[0].outputs[0].name.startswith("y-001-")


def test_slug_is_safe():
    assert ser.slug("Kurs C: 2027/Teil?1") == "kurs-c-2027-teil-1"
    assert ser.slug("  Lösungen   Woche  ") == "lösungen-woche"
    # "CON" allein wäre unter Windows reserviert, als Teil des Dateinamens nicht
    from pytlock import folder
    assert ser.slug("CON") == "con"
    assert folder.portability_issue("con-01-20270112.pytlock") is None


# --------------------------------------------------------------------------
# Seriendatei
# --------------------------------------------------------------------------

def test_save_load_roundtrip_and_relative_paths(tmp_path):
    srcs = _sources(tmp_path, 3)
    out = tmp_path / "gesperrt"
    out.mkdir()
    s = ser.new(tmp_path / "kurs", start=datetime(2027, 1, 12, 8), sources=srcs,
                repeat="workdays", every=2, out_dir=out, fmt="both", label="Aufgabe {n}")
    s.items[1].pinned = datetime(2027, 1, 20, 10, 0)
    s.save()
    data = json.loads(s.path.read_text(encoding="utf-8"))
    assert data["format"] == "pytlock-serie" and data["version"] == 1
    assert data["items"][0]["source"] == "quellen/Lösung 01.txt"      # relativ
    assert data["items"][2]["label"] == "Aufgabe 3"
    assert data["output"] == {"dir": "gesperrt", "format": "both"}
    # ganzen Ordner verschieben: alles bleibt gültig
    moved = tmp_path.parent / (tmp_path.name + "-verschoben")
    shutil.move(str(tmp_path), str(moved))
    try:
        t = ser.Series.load(moved / "kurs.pytlock-serie")
        assert t.name == "kurs" and t.rule.repeat == "workdays" and t.rule.every == 2
        assert t.items[0].source == moved / "quellen" / "Lösung 01.txt"
        assert t.items[1].pinned == datetime(2027, 1, 20, 10, 0)
        assert t.out_dir == moved / "gesperrt" and t.fmt == "both"
        assert [e.time for e in t.plan()] == [e.time for e in ser.Series.load(
            moved / "kurs.pytlock-serie").plan()]
    finally:
        shutil.move(str(moved), str(tmp_path))


@pytest.mark.parametrize("content", ["kein json", '{"format": "x"}',
                                     '{"format": "pytlock-serie", "version": 9}',
                                     '{"format": "pytlock-serie", "version": 1, "rule": {}}'])
def test_load_rejects_bad_files(tmp_path, content):
    p = tmp_path / "x.pytlock-serie"
    p.write_text(content)
    with pytest.raises(ser.SeriesError):
        ser.Series.load(p)


# --------------------------------------------------------------------------
# Prüfung
# --------------------------------------------------------------------------

def test_check_reports_problems(tmp_path):
    srcs = _sources(tmp_path, 3)
    s = ser.new(tmp_path / "k", start=datetime(2027, 1, 12, 8), sources=srcs)
    s.items[1].pinned = datetime(2027, 1, 12, 8)        # gleicher Termin wie Nr. 1
    srcs[2].unlink()
    plan = s.plan()
    plan[0].outputs[0].write_text("schon da")
    c = ser.check(s, plan, now=datetime(2027, 1, 15, tzinfo=timezone.utc))
    text = "\n".join(c.errors)
    assert "Nr. 3: Quelle nicht gefunden" in text
    assert "Nr. 1: Der Termin" in text and "Vergangenheit" in text
    assert "Nr. 1: Die Ausgabedatei gibt es schon" in text
    assert any("mehreren Dateien" in n for n in c.notes)
    ok = ser.check(s, plan, now=datetime(2026, 1, 1, tzinfo=timezone.utc), overwrite=True)
    assert [e for e in ok.errors if "Vergangenheit" in e or "gibt es schon" in e] == []


def test_check_empty_and_missing_outdir(tmp_path):
    s = ser.new(tmp_path / "k", start=datetime(2027, 1, 1, 8), sources=[],
                out_dir=tmp_path / "fehlt")
    assert ser.check(s).errors == ["Die Serie enthält keine Dateien."]
    s.items = [ser.Item(_sources(tmp_path, 1)[0])]
    assert any("Ausgabeordner nicht gefunden" in e for e in ser.check(s).errors)


# --------------------------------------------------------------------------
# Ablauf
# --------------------------------------------------------------------------

def _runner(fake_tle, tsa):
    latest = _now_round()
    fake_tle.set_latest(latest)
    return dict(drand=FakeDrand(latest), tle=fake_tle, post=tsa.post, anchors=tsa.anchors)


def test_run_encrypts_records_and_resumes(tmp_path, fake_tle, tsa):
    srcs = _sources(tmp_path, 3)
    s = ser.new(tmp_path / "kurs", start=_future_start(), sources=srcs, repeat="daily",
                label="Aufgabe {n}")
    s.save()
    srcs[1].rename(srcs[1].with_name("weg.txt"))           # Nr. 2 fehlt beim Lauf
    kw = _runner(fake_tle, tsa)
    seen = []
    outs = ser.run(s, on_item=seen.append, **kw)
    assert [(o.index, o.ok) for o in outs] == [(1, True), (2, False), (3, True)]
    assert seen == outs
    plan = s.plan()
    for e in (plan[0], plan[2]):
        assert e.done and e.outputs[0].is_file()
        with zipfile.ZipFile(e.outputs[0]) as z:
            meta = json.loads(z.read("pytlock.json"))
        assert meta["label"] == f"Aufgabe {e.index}"
        assert meta["drand"]["round"] == QUICKNET.round_at(e.time_local)
    # Zuordnung steht in der Datei
    data = json.loads(s.path.read_text(encoding="utf-8"))
    assert [r["source"] for r in data["results"]] == ["quellen/Lösung 01.txt",
                                                       "quellen/Lösung 03.txt"]
    assert all(len(r["payload_sha256"]) == 64 for r in data["results"])
    # Quelle zurück, erneuter Lauf: nur Nr. 2
    srcs[1].with_name("weg.txt").rename(srcs[1])
    t = ser.Series.load(s.path)
    outs2 = ser.run(t, **kw)
    assert [(o.index, o.ok, o.skipped) for o in outs2] == [
        (1, True, True), (2, True, False), (3, True, True)]
    assert len(json.loads(t.path.read_text(encoding="utf-8"))["results"]) == 3


def test_run_both_formats(tmp_path, fake_tle, tsa):
    from pytlock import sfx
    srcs = _sources(tmp_path, 2)
    s = ser.new(tmp_path / "k", start=_future_start(), sources=srcs, fmt="both")
    s.save()
    ser.run(s, **_runner(fake_tle, tsa))
    for e in s.plan():
        assert e.outputs[0].suffix == ".pytlock" and sfx.is_sfx(e.outputs[1])


def test_run_cancel_keeps_finished(tmp_path, fake_tle, tsa):
    import threading
    from pytlock.tle import Cancelled
    srcs = _sources(tmp_path, 3)
    s = ser.new(tmp_path / "k", start=_future_start(), sources=srcs)
    s.save()
    cancel = threading.Event()

    def after(o):
        if o.index == 1:
            cancel.set()

    with pytest.raises(Cancelled):
        ser.run(s, cancel=cancel, on_item=after, **_runner(fake_tle, tsa))
    t = ser.Series.load(s.path)
    assert [e.done for e in t.plan()] == [True, False, False]


def test_decrypt_series_output_restores_original(tmp_path, fake_tle, tsa):
    srcs = _sources(tmp_path, 1)
    s = ser.new(tmp_path / "k", start=_future_start(), sources=srcs)
    s.save()
    kw = _runner(fake_tle, tsa)
    ser.run(s, **kw)
    e = s.plan()[0]
    later = QUICKNET.round_at(e.time_local) + 1
    fake_tle.set_latest(later)
    out = tmp_path / "ziel"
    out.mkdir()
    r = core.decrypt_file(e.outputs[0], out, drand=FakeDrand(later), tle=fake_tle,
                          anchors=tsa.anchors)
    assert r.output.name == "Lösung 01.txt" and r.output.read_text() == "Inhalt 1"


# --------------------------------------------------------------------------
# Kommandozeile
# --------------------------------------------------------------------------

def _cli_settings(monkeypatch, tmp_path, fake_tle, tsa):
    from pytlock import cli
    from pytlock.config import Settings
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "none.json"))
    latest = _now_round()
    fake_tle.set_latest(latest)
    monkeypatch.setattr(Settings, "drand", lambda self: FakeDrand(latest))
    monkeypatch.setattr(Settings, "tle", lambda self: fake_tle)
    real_load = Settings.load.__func__

    def load(cls):
        st = real_load(cls)
        st.post, st.anchors = tsa.post, tsa.anchors
        return st
    monkeypatch.setattr(Settings, "load", classmethod(load))
    return cli


def test_cli_series_init_show_run(tmp_path, fake_tle, tsa, monkeypatch, capsys):
    cli = _cli_settings(monkeypatch, tmp_path, fake_tle, tsa)
    srcs = _sources(tmp_path, 3)
    start = _future_start().strftime("%Y-%m-%dT%H:%M")
    f = tmp_path / "Kurs C.pytlock-serie"
    assert cli.main(["--lang", "de", "series", "init", str(f), *map(str, srcs), "--start", start,
                     "--repeat", "workdays", "--label", "Aufgabe {n}", "--format", "both"]) == 0
    out = capsys.readouterr().out
    assert "Seriendatei gespeichert" in out and "kurs-c-01-" in out and "„Aufgabe 1“" in out
    assert cli.main(["--lang", "de", "series", "init", str(f), str(srcs[0]), "--start", start]) == 1  # nicht überschreiben
    capsys.readouterr()
    assert cli.main(["--lang", "de", "series", "show", str(f)]) == 0
    assert "offen" in capsys.readouterr().out
    assert cli.main(["--lang", "de", "series", "run", str(f)]) == 0
    out = capsys.readouterr().out
    assert "3 von 3 verschlüsselt, 0 fehlgeschlagen, 0 übersprungen" in out
    assert len(list(tmp_path.glob("kurs-c-*.pytlock"))) == 3
    assert len(list(tmp_path.glob("kurs-c-*.tlock.html"))) == 3
    assert cli.main(["--lang", "de", "series", "run", str(f)]) == 0
    assert "0 von 3 verschlüsselt, 0 fehlgeschlagen, 3 übersprungen" in capsys.readouterr().out


def test_cli_series_refuses_past(tmp_path, fake_tle, tsa, monkeypatch, capsys):
    cli = _cli_settings(monkeypatch, tmp_path, fake_tle, tsa)
    srcs = _sources(tmp_path, 1)
    f = tmp_path / "alt.pytlock-serie"
    cli.main(["--lang", "de", "series", "init", str(f), str(srcs[0]), "--start", "2020-01-01T08:00"])
    capsys.readouterr()
    assert cli.main(["--lang", "de", "series", "run", str(f)]) == 1
    err = capsys.readouterr().err
    assert "Nicht gestartet" in err and "Vergangenheit" in err
    assert not list(tmp_path.glob("alt-*.pytlock"))


def test_cli_label_for_single_file(tmp_path, fake_tle, tsa, monkeypatch, capsys):
    cli = _cli_settings(monkeypatch, tmp_path, fake_tle, tsa)
    src = _sources(tmp_path, 1)[0]
    out = tmp_path / "a.pytlock"
    when = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%dT%H:%MZ")
    assert cli.main(["--lang", "de", "encrypt", str(src), "--at", when, "-o", str(out), "--label", "Aufgabe 7"]) == 0
    capsys.readouterr()
    assert cli.main(["--lang", "de", "info", str(out)]) == 0
    assert "Bezeichnung: Aufgabe 7" in capsys.readouterr().out


def test_cli_init_refuses_missing_sources(tmp_path, fake_tle, tsa, monkeypatch, capsys):
    cli = _cli_settings(monkeypatch, tmp_path, fake_tle, tsa)
    ok = _sources(tmp_path, 1)[0]
    f = tmp_path / "k.pytlock-serie"
    assert cli.main(["--lang", "de", "series", "init", str(f), str(ok), str(tmp_path / "tippfehler.txt"),
                     "--start", "2027-01-12T08:00"]) == 1
    err = capsys.readouterr().err
    assert "Serie nicht angelegt" in err and "tippfehler.txt" in err and "Lösung 01" not in err
    assert not f.exists()


def test_cli_init_existing_series_file_message(tmp_path, fake_tle, tsa, monkeypatch, capsys):
    cli = _cli_settings(monkeypatch, tmp_path, fake_tle, tsa)
    src = _sources(tmp_path, 1)[0]
    f = tmp_path / "k.pytlock-serie"
    args = ["--lang", "de", "series", "init", str(f), str(src), "--start", "2027-01-12T08:00"]
    assert cli.main(args) == 0
    before = f.read_bytes()
    capsys.readouterr()
    assert cli.main(args) == 1
    err = capsys.readouterr().err
    assert err.startswith("Die Seriendatei gibt es schon:") and "series show" in err
    assert "Ausgabedatei" not in err and "\n\n" not in err
    assert f.read_bytes() == before


def test_cli_progress_shows_translated_phases(tmp_path, fake_tle, tsa, monkeypatch, capsys):
    cli = _cli_settings(monkeypatch, tmp_path, fake_tle, tsa)
    srcs = _sources(tmp_path, 1)
    f = tmp_path / "k.pytlock-serie"
    start = _future_start().strftime("%Y-%m-%dT%H:%M")
    cli.main(["--lang", "de", "series", "init", str(f), str(srcs[0]), "--start", start])
    capsys.readouterr()
    assert cli.main(["--lang", "de", "series", "run", str(f)]) == 0
    err = capsys.readouterr().err
    assert "Nr. 1: Hole Zeitstempel: 100 %" in err
    assert "timestamp" not in err and "encrypt:" not in err


def test_cli_errors_are_single_line(tmp_path, fake_tle, tsa, monkeypatch, capsys):
    cli = _cli_settings(monkeypatch, tmp_path, fake_tle, tsa)
    assert cli.main(["--lang", "de", "info", str(tmp_path / "gibtsnicht.pytlock")]) == 1
    err = capsys.readouterr().err
    assert err.startswith("Fehler: ") and "\n\n" not in err


def test_once_puts_all_files_on_one_date(tmp_path):
    r = ser.Rule(datetime(2027, 1, 12, 8, 0), "once", 0)      # Abstand egal
    assert r.occurrences(3) == [datetime(2027, 1, 12, 8, 0)] * 3
    srcs = _sources(tmp_path, 3)
    s = ser.new(tmp_path / "k", start=datetime(2027, 1, 12, 8), sources=srcs, repeat="once")
    plan = s.plan()
    assert [o.outputs[0].name for o in plan] == [
        "k-01-20270112.pytlock", "k-02-20270112.pytlock", "k-03-20270112.pytlock"]
    assert all(e.group is None for e in plan)                 # gewollt, keine Markierung
    c = ser.check(s, plan, now=datetime(2026, 1, 1, tzinfo=timezone.utc))
    assert c.errors == [] and c.notes == []
    s.save()
    assert ser.Series.load(s.path).rule.repeat == "once"


def test_cli_init_once(tmp_path, fake_tle, tsa, monkeypatch, capsys):
    cli = _cli_settings(monkeypatch, tmp_path, fake_tle, tsa)
    srcs = _sources(tmp_path, 2)
    f = tmp_path / "k.pytlock-serie"
    assert cli.main(["--lang", "de", "series", "init", str(f), *map(str, srcs),
                     "--start", "2027-01-12T08:00", "--repeat", "once"]) == 0
    out = capsys.readouterr().out
    assert out.count("Di 12.01.2027 08:00") >= 3 and "[A]" not in out


# --------------------------------------------------------------------------
# Kalender
# --------------------------------------------------------------------------

def _unfold(ics: str) -> list[str]:
    return ics.replace("\r\n ", "").split("\r\n")


def test_ics_one_event_per_date_neutral_titles(tmp_path):
    srcs = _sources(tmp_path, 3)                # „Lösung 01.txt“ … – geheim
    s = ser.new(tmp_path / "Kurs C, Teil 1", start=datetime(2027, 3, 23, 8, 0), sources=srcs,
                label="Aufgabe {n}", fmt="both")
    s.items[2].pinned = datetime(2027, 3, 30, 8, 0)          # gleicher Termin wie Nr. 2
    s.items[1].label = None                                  # ohne Bezeichnung -> Nr.
    ics = ser.to_ics(s, now=datetime(2026, 12, 12, tzinfo=timezone.utc))
    assert ics.endswith("END:VCALENDAR\r\n") and "\n" not in ics.replace("\r\n", "")
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n"))
    lines = _unfold(ics)
    assert lines.count("BEGIN:VEVENT") == 2
    summaries = [x for x in lines if x.startswith("SUMMARY:")]
    assert summaries == ["SUMMARY:Kurs C\\, Teil 1: Freigabe Aufgabe 1",
                         "SUMMARY:Kurs C\\, Teil 1: Freigabe Nr. 2\\, Aufgabe 3"]
    assert "Lösung" not in ics                               # Originalnamen bleiben verborgen
    starts = [x for x in lines if x.startswith("DTSTART:")]
    want = ser.local(datetime(2027, 3, 23, 8, 0)).astimezone(timezone.utc)
    assert starts[0] == "DTSTART:" + want.strftime("%Y%m%dT%H%M%SZ")
    desc = [x for x in lines if x.startswith("DESCRIPTION:")][1]
    assert "-03-20270330.pytlock" in desc and "-03-20270330.tlock.html" in desc
    uids = [x for x in lines if x.startswith("UID:")]
    assert len(set(uids)) == 2 and all("," not in u for u in uids)


def test_ics_path_next_to_series_file(tmp_path):
    s = ser.new(tmp_path / "Kurs C", start=datetime(2027, 1, 1, 8), sources=_sources(tmp_path, 1))
    assert ser.ics_path(s) == tmp_path / "Kurs C.ics"


def test_cli_series_ics(tmp_path, fake_tle, tsa, monkeypatch, capsys):
    cli = _cli_settings(monkeypatch, tmp_path, fake_tle, tsa)
    srcs = _sources(tmp_path, 3)
    f = tmp_path / "k.pytlock-serie"
    cli.main(["--lang", "de", "series", "init", str(f), *map(str, srcs),
              "--start", "2027-01-12T08:00", "--repeat", "once"])
    capsys.readouterr()
    assert cli.main(["--lang", "de", "series", "ics", str(f)]) == 0
    assert "(1 Termin(e))" in capsys.readouterr().out
    assert _unfold((tmp_path / "k.ics").read_bytes().decode("utf-8")).count("BEGIN:VEVENT") == 1
    out = tmp_path / "anders.ics"
    assert cli.main(["--lang", "de", "series", "ics", str(f), "-o", str(out)]) == 0 and out.is_file()


def test_check_refuses_html_for_large_source(tmp_path, monkeypatch):
    from pytlock import sfx
    monkeypatch.setattr(sfx, "MAX_SOURCE_SIZE", 100)
    srcs = _sources(tmp_path, 2)
    srcs[1].write_bytes(b"x" * 500)
    s = ser.new(tmp_path / "k", start=datetime(2027, 1, 12, 8), sources=srcs, fmt="both")
    errs = ser.check(s, now=datetime(2026, 1, 1, tzinfo=timezone.utc)).errors
    assert errs == ["Nr. 2: zu groß für die selbstentschlüsselnde Datei (höchstens 0 MB) – "
                    "„.tlock.html“ abwählen oder die Datei entfernen."]
    s.fmt = "pytlock"
    assert ser.check(s, now=datetime(2026, 1, 1, tzinfo=timezone.utc)).errors == []


def test_slug_drops_awkward_characters():
    assert ser.slug("Kurs & C") == "kurs-c"
    assert ser.slug("Frank's #1") == "frank-s-1"
    assert ser.slug("Übung (Teil 2)") == "übung-teil-2"


def test_mixed_files_and_folders(tmp_path, fake_tle, tsa):
    """Eine Serie darf Dateien und Ordner mischen; jeder Ordner wird ein Container."""
    f = tmp_path / "loesung-1.txt"
    f.write_text("Eins")
    d = tmp_path / "Loesung 2"
    (d / "src").mkdir(parents=True)
    (d / "src" / "main.c").write_text("int main(void){return 0;}\n")
    (d / "README.md").write_text("Zwei")
    s = ser.new(tmp_path / "gemischt", start=_future_start(), sources=[f, d],
                prefix="fi-2026", label="Aufgabe {n}", label_in_name=True)
    s.save()
    out = ser.run(s, **_runner(fake_tle, tsa))
    assert all(o.ok for o in out), [o.error for o in out]
    plan = s.plan()
    assert [e.outputs[0].name.split("-")[-2:] for e in plan][0][-1] == "1.pytlock"
    for e, expect in zip(plan, ("file", "folder")):
        later = QUICKNET.round_at(e.time_local) + 1
        fake_tle.set_latest(later)
        dest = tmp_path / f"ziel-{expect}"
        dest.mkdir()
        r = core.decrypt_file(e.outputs[0], dest, drand=FakeDrand(later), tle=fake_tle,
                              anchors=tsa.anchors)
        if expect == "file":
            assert r.output.read_text() == "Eins"
        else:
            assert r.kind == "folder"
            assert (r.output / "src" / "main.c").is_file()
            assert (r.output / "README.md").read_text() == "Zwei"


def test_label_template_with_name(tmp_path):
    srcs = _sources(tmp_path, 2)
    s = ser.new(tmp_path / "k", start=_future_start(), sources=srcs, label="{n}: {name}")
    assert [it.label for it in s.items] == [f"1: {srcs[0].stem}", f"2: {srcs[1].stem}"]
    assert ser.source_name(tmp_path) == tmp_path.name
