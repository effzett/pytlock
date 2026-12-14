from datetime import datetime, timedelta, timezone

from pytlock import strings as S
from pytlock.cli import parse_when


def test_parse_iso_with_zone():
    assert parse_when("2027-01-01T12:00Z") == datetime(2027, 1, 1, 12, tzinfo=timezone.utc)


def test_parse_iso_local_gets_zone():
    assert parse_when("2027-01-01T12:00").tzinfo is not None


def test_parse_duration():
    d = parse_when("2h") - datetime.now(timezone.utc)
    assert timedelta(hours=1, minutes=59) < d <= timedelta(hours=2)


def test_fmt_duration():
    assert S.fmt_duration(90061) == "1 Tag 1 Std. 1 Min. 1 Sek."
    assert S.fmt_duration(59) == "59 Sek."


def test_cli_default_output_is_free_name_and_overwrite_flag(tmp_path, monkeypatch):
    from pytlock import cli, core
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "none.json"))
    seen = []

    class Stop(Exception):
        pass

    def fake_encrypt(src, out, target, **kw):
        seen.append((out, kw.get("overwrite")))
        raise Stop()

    monkeypatch.setattr(core, "encrypt_file", fake_encrypt)
    # Ohne tle/Netz (wie in der CI): Settings liefern Attrappen
    monkeypatch.setattr(cli.Settings, "tle", lambda self: object())
    monkeypatch.setattr(cli.Settings, "drand", lambda self: object())
    src = tmp_path / "a.txt"
    src.write_text("x")
    when = "2030-01-01T12:00Z"
    taken = tmp_path / core.default_output_name(parse_when(when))
    taken.write_text("schon da")
    import pytest
    with pytest.raises(Stop):
        cli.main(["encrypt", str(src), "--at", when])
    assert seen[-1] == (taken.with_name(taken.stem + " (1).pytlock"), False)
    with pytest.raises(Stop):
        cli.main(["encrypt", str(src), "--at", when, "-o", str(taken), "--overwrite"])
    assert seen[-1] == (taken, True)


def test_cli_format_both_and_html_alias(tmp_path, monkeypatch):
    import pytest
    from pytlock import cli, core
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "none.json"))
    seen = []

    class Stop(Exception):
        pass

    def fake_encrypt(src, out, target, **kw):
        seen.append((out, kw.get("self_decrypting"), kw.get("html_copy")))
        raise Stop()

    monkeypatch.setattr(core, "encrypt_file", fake_encrypt)
    # Ohne tle/Netz (wie in der CI): Settings liefern Attrappen
    monkeypatch.setattr(cli.Settings, "tle", lambda self: object())
    monkeypatch.setattr(cli.Settings, "drand", lambda self: object())
    src = tmp_path / "a.txt"
    src.write_text("x")
    when = "2030-01-01T12:00Z"
    with pytest.raises(Stop):
        cli.main(["encrypt", str(src), "--at", when, "--format", "both"])
    out, only_html, html = seen[-1]
    assert out.suffix == ".pytlock" and not only_html and html == core.html_sibling(out)
    with pytest.raises(Stop):
        cli.main(["encrypt", str(src), "--at", when, "--html"])
    out, only_html, html = seen[-1]
    assert out.name.endswith(".tlock.html") and only_html and html is None


def _cli_env(monkeypatch, tmp_path, fake_tle, tsa, latest):
    from conftest import FakeDrand
    from pytlock import cli
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "none.json"))
    monkeypatch.setenv("PYTLOCK_LANG", "de")
    state = {"latest": latest}
    monkeypatch.setattr(cli.Settings, "tle", lambda self: fake_tle)
    monkeypatch.setattr(cli.Settings, "drand", lambda self: FakeDrand(state["latest"]))
    orig = cli.Settings.load

    def load(*a, **k):
        s = orig(*a, **k)
        s.post, s.anchors = tsa.post, tsa.anchors
        return s
    monkeypatch.setattr(cli.Settings, "load", staticmethod(load))
    return state


def test_cli_password_encrypt_info_decrypt(tmp_path, monkeypatch, fake_tle, tsa, capsys):
    from pytlock import cli
    from pytlock.drand import QUICKNET
    latest = 20_000_000
    state = _cli_env(monkeypatch, tmp_path, fake_tle, tsa, latest)
    src = tmp_path / "a.txt"
    src.write_text("Lösung")
    pw = tmp_path / "pw.txt"
    pw.write_text("Jahrgang 2026\n", encoding="utf-8")
    when = (QUICKNET.round_time(latest + 50)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = tmp_path / "a.pytlock"
    assert cli.main(["encrypt", str(src), "--at", when, "-o", str(out),
                     "--password-file", str(pw), "--prefix", "FI 2026"]) == 0
    capsys.readouterr()
    assert cli.main(["info", str(out)]) == 0
    assert "Kennwort: ja, Hinweis: fi-2026" in capsys.readouterr().out
    state["latest"] = latest + 60
    fake_tle.set_latest(latest + 60)
    dest = tmp_path / "dest"
    dest.mkdir()
    # ohne Kennwort und ohne Terminal: klare Meldung, nichts geschrieben
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert cli.main(["decrypt", str(out), "-d", str(dest)]) == 1
    assert "Kennwort" in capsys.readouterr().err and not list(dest.iterdir())
    bad = tmp_path / "bad.txt"
    bad.write_text("falsch")
    assert cli.main(["decrypt", str(out), "-d", str(dest), "--password-file", str(bad)]) == 1
    assert "falsch" in capsys.readouterr().err
    assert cli.main(["decrypt", str(out), "-d", str(dest), "--password-file", str(pw)]) == 0
    assert (dest / "a.txt").read_text() == "Lösung"


def test_cli_password_prompt_mismatch(tmp_path, monkeypatch, fake_tle, tsa, capsys):
    from pytlock import cli
    _cli_env(monkeypatch, tmp_path, fake_tle, tsa, 20_000_000)
    src = tmp_path / "a.txt"
    src.write_text("x")
    answers = iter(["eins", "zwei"])
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": next(answers))
    assert cli.main(["encrypt", str(src), "--at", "2h", "--password"]) == 1
    assert "stimmen nicht überein" in capsys.readouterr().err
    assert not list(tmp_path.glob("*.pytlock"))


def test_cli_series_password(tmp_path, monkeypatch, fake_tle, tsa, capsys):
    import json
    from pytlock import cli, core
    _cli_env(monkeypatch, tmp_path, fake_tle, tsa, 20_000_000)
    files = []
    for i in (1, 2):
        f = tmp_path / f"l{i}.txt"
        f.write_text(f"L{i}")
        files.append(str(f))
    sfile = tmp_path / "kurs.pytlock-serie"
    start = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT08:00")
    assert cli.main(["series", "init", str(sfile), *files, "--start", start,
                     "--prefix", "fi-2026", "--password"]) == 0
    data = json.loads(sfile.read_text(encoding="utf-8"))
    assert data["password"] == {"hint": "fi-2026"}
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert cli.main(["series", "run", str(sfile)]) == 1          # kein Kennwort
    pw = tmp_path / "pw"
    pw.write_text("geheim")
    assert cli.main(["series", "run", str(sfile), "--password-file", str(pw)]) == 0
    outs = sorted(tmp_path.glob("fi-2026-*.pytlock"))
    assert len(outs) == 2
    info = core.inspect(outs[0])
    assert info.password_required and info.password_hint == "fi-2026"
    assert "geheim" not in sfile.read_text(encoding="utf-8")


def test_cli_label_in_name(tmp_path, monkeypatch):
    import pytest
    from pytlock import cli, core
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "none.json"))
    seen = []

    class Stop(Exception):
        pass

    def fake_encrypt(src, out, target, **kw):
        seen.append(out)
        raise Stop()
    monkeypatch.setattr(core, "encrypt_file", fake_encrypt)
    monkeypatch.setattr(cli.Settings, "tle", lambda self: object())
    monkeypatch.setattr(cli.Settings, "drand", lambda self: object())
    src = tmp_path / "a.txt"
    src.write_text("x")
    with pytest.raises(Stop):
        cli.main(["encrypt", str(src), "--at", "2030-01-01T12:00Z", "--prefix", "fi",
                  "--label", "Aufgabe 7", "--label-in-name"])
    assert seen[-1].name == "fi-01-20300101-aufgabe-7.pytlock" or \
        seen[-1].name.endswith("-aufgabe-7.pytlock")


def test_cli_prefix_password_check(tmp_path, monkeypatch, fake_tle, tsa, capsys):
    from pytlock import cli
    _cli_env(monkeypatch, tmp_path, fake_tle, tsa, 20_000_000)
    pw1 = tmp_path / "pw1"
    pw1.write_text("eins")
    pw2 = tmp_path / "pw2"
    pw2.write_text("zwei")

    def enc(name, *extra):
        src = tmp_path / name
        src.write_text("x")
        return cli.main(["encrypt", str(src), "--at", "2h", "--prefix", "fi-2026", *extra])
    assert enc("a.txt", "--password-file", str(pw1)) == 0
    assert "Prüfwert" in capsys.readouterr().out
    assert enc("b.txt", "--password-file", str(pw2)) == 1
    assert "passt nicht" in capsys.readouterr().err
    assert enc("c.txt") == 1                                    # ohne Kennwort
    assert "--no-password-check" in capsys.readouterr().err
    assert enc("d.txt", "--no-password-check") == 0
