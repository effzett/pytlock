"""Kennzeichen und durchlaufende Nummern: <kennzeichen>-<nr>-<JJJJMMTT>."""
import json
from datetime import datetime, timedelta, timezone

from pytlock import naming
from pytlock import series as ser


def test_normalize_and_name():
    assert naming.normalize("  FI 2026 ") == "fi-2026"
    assert naming.normalize("") == "" and naming.normalize(None) == ""
    when = datetime(2027, 1, 12, 8, 0)
    assert naming.numbered_name("fi-2026", 3, when) == "fi-2026-03-20270112.pytlock"
    assert naming.numbered_name("fi-2026", 3, when, html=True) == "fi-2026-03-20270112.tlock.html"
    assert naming.numbered_name("fi-2026", 123, when) == "fi-2026-123-20270112.pytlock"


def test_next_number_ignores_other_prefixes_and_files(tmp_path):
    for n in ("fi-2026-01-20270112.pytlock", "fi-2026-02-20270119.tlock.html",
              "fi-2026-07-20270301.pytlock", "fi-2027-09-20280101.pytlock",
              "fi-2026-x-20270112.pytlock", "fi-2026-05-2027.pytlock", "notiz.txt",
              "fi-2026-11-20270112.pytlock.part"):
        (tmp_path / n).write_text("x")
    assert naming.used_numbers(tmp_path, "fi-2026") == {1, 2, 7}
    assert naming.next_number(tmp_path, "fi-2026") == 8
    assert naming.next_number(tmp_path, "fi-2027") == 10
    assert naming.next_number(tmp_path, "ae-2026") == 1
    assert naming.next_number(tmp_path / "fehlt", "fi-2026") == 1


def _sources(tmp_path, n):
    d = tmp_path / "q"
    d.mkdir(exist_ok=True)
    out = []
    for i in range(1, n + 1):
        p = d / f"L{i}.txt"
        p.write_text(str(i))
        out.append(p)
    return out


def test_series_with_prefix_continues_numbering(tmp_path):
    (tmp_path / "fi-2026-05-20261201.pytlock").write_text("x")       # schon vorhanden
    s = ser.new(tmp_path / "Kurs", start=datetime(2027, 1, 12, 8), sources=_sources(tmp_path, 3),
                prefix="FI 2026", out_dir=tmp_path, fmt="both")
    assert s.prefix == "fi-2026" and s.start == 6
    names = [o.name for e in s.plan() for o in e.outputs]
    assert names == ["fi-2026-06-20270112.pytlock", "fi-2026-06-20270112.tlock.html",
                     "fi-2026-07-20270119.pytlock", "fi-2026-07-20270119.tlock.html",
                     "fi-2026-08-20270126.pytlock", "fi-2026-08-20270126.tlock.html"]
    s.save()
    data = json.loads(s.path.read_text(encoding="utf-8"))
    assert data["naming"] == {"prefix": "fi-2026", "start": 6}
    t = ser.Series.load(s.path)
    assert (t.prefix, t.start) == ("fi-2026", 6)
    # Startnummer bleibt fest, auch wenn inzwischen höhere Nummern existieren
    (tmp_path / "fi-2026-09-20270301.pytlock").write_text("x")
    assert ser.Series.load(s.path).plan()[0].outputs[0].name.startswith("fi-2026-06-")


def test_series_without_prefix_unchanged(tmp_path):
    s = ser.new(tmp_path / "Kurs", start=datetime(2027, 1, 12, 8), sources=_sources(tmp_path, 2))
    assert s.prefix is None
    assert s.plan()[0].outputs[0].name == "kurs-01-20270112.pytlock"
    s.save()
    assert "naming" not in json.loads(s.path.read_text(encoding="utf-8"))


def test_explicit_start_number_and_width(tmp_path):
    s = ser.new(tmp_path / "k", start=datetime(2027, 1, 12, 8), sources=_sources(tmp_path, 2),
                prefix="ae", start_number=99, repeat="daily")
    assert [e.outputs[0].name for e in s.plan()] == ["ae-099-20270112.pytlock",
                                                     "ae-100-20270113.pytlock"]


def test_cli_single_files_continue_after_series(tmp_path, fake_tle, tsa, monkeypatch, capsys):
    from test_series import _cli_settings
    cli = _cli_settings(monkeypatch, tmp_path, fake_tle, tsa)
    srcs = _sources(tmp_path, 3)
    f = tmp_path / "k.pytlock-serie"
    start = (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%dT08:00")
    assert cli.main(["--lang", "de", "series", "init", str(f), *map(str, srcs[:2]),
                     "--start", start, "--prefix", "fi-2026", "--out", str(srcs[0].parent)]) == 0
    assert cli.main(["--lang", "de", "series", "run", str(f)]) == 0
    capsys.readouterr()
    when = (datetime.now(timezone.utc) + timedelta(days=9)).strftime("%Y-%m-%dT%H:%MZ")
    assert cli.main(["--lang", "de", "encrypt", str(srcs[2]), "--at", when,
                     "--prefix", "fi-2026"]) == 0
    names = sorted(p.name for p in srcs[0].parent.glob("fi-2026-*"))
    assert [n.split("-")[2] for n in names] == ["01", "02", "03"]
    assert naming.next_number(srcs[0].parent, "fi-2026") == 4


def test_label_in_name():
    from datetime import datetime
    from pytlock import core, naming
    when = datetime(2027, 1, 12, 8, 0)
    assert naming.label_part("Aufgabe 3: Bäume & Ketten!") == "aufgabe-3-baeume-ketten"
    assert naming.label_part("Größe/Café") == "groesse-cafe"
    assert naming.label_part("  ") == "" and naming.label_part(None) == ""
    assert len(naming.label_part("x" * 200)) == naming.LABEL_MAX
    assert naming.numbered_name("fi-2026", 3, when, label="Aufgabe 3") == \
        "fi-2026-03-20270112-aufgabe-3.pytlock"
    assert core.default_output_name(when.astimezone(), label="Aufgabe 3").endswith(
        "Z-aufgabe-3.pytlock")


def test_numbering_counts_names_with_label(tmp_path):
    from pytlock import naming
    (tmp_path / "fi-2026-04-20270112-aufgabe-4.pytlock").write_text("x")
    (tmp_path / "fi-2026-05-20270113.tlock.html").write_text("x")
    (tmp_path / "fi-2026-x-20270113.pytlock").write_text("x")          # kein Muster
    assert naming.used_numbers(tmp_path, "fi-2026") == {4, 5}
    assert naming.next_number(tmp_path, "fi-2026") == 6
