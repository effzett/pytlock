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
