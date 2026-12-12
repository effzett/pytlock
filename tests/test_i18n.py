"""Zweisprachigkeit: Kataloge vollständig, Sprachwahl, CLI, Browserseite."""
import json
import re
import shutil
import string
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import FakeDrand
from pytlock import cli, core
from pytlock import strings as S
from pytlock import strings_de, strings_en
from pytlock.config import Settings
from pytlock.drand import QUICKNET

LATEST = 20_000_000
ROOT = Path(__file__).resolve().parents[1]
SFX = ROOT / "src" / "pytlock" / "data" / "sfx"


@pytest.fixture(autouse=True)
def _german_afterwards():
    yield
    S.set_language("de")


def _public(mod):
    return {k: getattr(mod, k) for k in dir(mod) if not k.startswith("_")}


def _fields(text):
    return {f[1] for f in string.Formatter().parse(text) if f[1]}


# --------------------------------------------------------------------------
# Kataloge
# --------------------------------------------------------------------------

def test_catalogs_have_same_names():
    de, en = _public(strings_de), _public(strings_en)
    assert set(de) == set(en), (set(de) ^ set(en))


def test_catalogs_have_same_placeholders():
    de, en = _public(strings_de), _public(strings_en)
    for k, v in de.items():
        if isinstance(v, str):
            assert _fields(v) == _fields(en[k]), k


def test_english_catalog_contains_no_german():
    umlauts = re.compile(r"[äöüÄÖÜß]")
    for k, v in _public(strings_en).items():
        if isinstance(v, str) and k != "MENU_LANGUAGE":   # zweisprachig gewollt
            assert not umlauts.search(v), (k, v)


def test_switch_changes_texts_and_helpers():
    assert S.BTN_ENCRYPT == "Zeitgesperrt verschlüsseln"
    S.set_language("en")
    assert S.BTN_ENCRYPT == "Encrypt with time lock"
    assert S.fmt_duration(90061) == "1 day 1 h 1 min 1 s"
    assert "and 5 more" in S.fmt_items([str(i) for i in range(20)])


@pytest.mark.parametrize("setting,system,env,expected", [
    (None, "de_DE.UTF-8", None, "de"),
    (None, "de-AT", None, "de"),
    (None, "en_US.UTF-8", None, "en"),
    (None, "fr_FR.UTF-8", None, "en"),
    (None, "C.UTF-8", None, "en"),
    ("en", "de_DE", None, "en"),
    ("de", "en_US", None, "de"),
    ("xx", "de_DE", None, "de"),
    ("en", "de_DE", "de", "de"),
])
def test_detect_language(monkeypatch, setting, system, env, expected):
    if env:
        monkeypatch.setenv("PYTLOCK_LANG", env)
    else:
        monkeypatch.delenv("PYTLOCK_LANG", raising=False)
    assert S.detect_language(setting, system=system) == expected


def test_unknown_language_rejected():
    with pytest.raises(ValueError):
        S.set_language("fr")


def test_error_messages_follow_language(tmp_path):
    bad = tmp_path / "x.pytlock"
    bad.write_bytes(b"kein zip")
    with pytest.raises(core.FormatError, match="Keine pytlock-Datei"):
        core.inspect(bad)
    S.set_language("en")
    with pytest.raises(core.FormatError, match="Not a pytlock file"):
        core.inspect(bad)


# --------------------------------------------------------------------------
# Einstellung
# --------------------------------------------------------------------------

def test_save_language_keeps_other_settings(tmp_path, monkeypatch):
    cfg = tmp_path / "pytlock.json"
    cfg.write_text(json.dumps({"relays": ["https://r.example/"]}), encoding="utf-8")
    monkeypatch.setenv("PYTLOCK_CONFIG", str(cfg))
    Settings.save_language("en")
    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert data == {"relays": ["https://r.example/"], "language": "en"}
    assert Settings.saved_language() == "en"
    assert Settings.load().language == "en"


def test_save_language_creates_file_and_ignores_broken(tmp_path, monkeypatch):
    cfg = tmp_path / "neu.json"
    monkeypatch.setenv("PYTLOCK_CONFIG", str(cfg))
    Settings.save_language("de")
    assert json.loads(cfg.read_text())["language"] == "de"
    cfg.write_text("{kaputt", encoding="utf-8")
    Settings.save_language("en")                     # überschreibt nichts Fremdes
    assert cfg.read_text() == "{kaputt"
    assert Settings.saved_language() is None


# --------------------------------------------------------------------------
# Kommandozeile
# --------------------------------------------------------------------------

def test_cli_lang_flag(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "none.json"))
    bad = tmp_path / "x.pytlock"
    bad.write_bytes(b"x")
    assert cli.main(["--lang", "en", "info", str(bad)]) == 1
    assert "Not a pytlock file" in capsys.readouterr().err
    assert cli.main(["info", str(bad), "--lang", "de"]) == 1
    assert "Keine pytlock-Datei" in capsys.readouterr().err


def test_cli_help_in_english(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "none.json"))
    with pytest.raises(SystemExit):
        cli.main(["--lang", "en", "encrypt", "--help"])
    out = capsys.readouterr().out
    assert "target time" in out and "Zielzeit" not in out


def test_cli_uses_system_language(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "none.json"))
    monkeypatch.delenv("PYTLOCK_LANG", raising=False)
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("LANG", "en_GB.UTF-8")
    bad = tmp_path / "x.pytlock"
    bad.write_bytes(b"x")
    cli.main(["info", str(bad)])
    assert "Not a pytlock file" in capsys.readouterr().err


# --------------------------------------------------------------------------
# Container-Anleitung
# --------------------------------------------------------------------------

def test_readme_in_container_is_bilingual(tmp_path, fake_tle, tsa):
    import zipfile
    src = tmp_path / "a.txt"
    src.write_text("x")
    dst = tmp_path / "a.pytlock"
    S.set_language("en")
    core.encrypt_file(src, dst, QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1),
                      drand=FakeDrand(LATEST), tle=fake_tle, post=tsa.post, anchors=tsa.anchors)
    with zipfile.ZipFile(dst) as z:
        text = z.read(core.README).decode("utf-8")
    assert "=== Deutsch ===" in text and "=== English ===" in text
    assert "tle -d -o datei payload.age" in text and "tle -d -o file payload.age" in text


# --------------------------------------------------------------------------
# Selbstentschlüsselnde Seite
# --------------------------------------------------------------------------

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node nicht installiert")


def _js_object(src: str, var: str) -> dict:
    m = re.search(r"var " + var + r" = (\{[\s\S]*?\n  \});", src)
    assert m, var
    # Code über stdin und Ausgabe ausdrücklich als UTF-8: unter Windows wären
    # Kommandozeile und Ausgabe sonst im ANSI-Zeichensatz (cp1252).
    out = subprocess.run([NODE], input="process.stdout.write(JSON.stringify(" + m.group(1) + "))",
                         capture_output=True, encoding="utf-8", check=True)
    return json.loads(out.stdout)


@needs_node
def test_page_dictionaries_complete():
    ui = _js_object((SFX / "template.html").read_text(encoding="utf-8"), "UI")
    msg = _js_object((SFX / "sfx-core.js").read_text(encoding="utf-8"), "MSG")
    for d in (ui, msg):
        assert set(d["de"]) == set(d["en"]), set(d["de"]) ^ set(d["en"])
    html = (SFX / "template.html").read_text(encoding="utf-8")
    used = set(re.findall(r'data-i18n(?:-html)?="(\w+)"', html))
    used |= set(re.findall(r"tr\('(\w+)'", html))
    assert used <= set(ui["de"]), used - set(ui["de"])


@needs_node
@pytest.mark.parametrize("lang,expect", [
    ("de-DE", {"lang": "de", "h1": "Zeitgesperrte Datei", "status": "Keine Verbindung zum drand-Netz",
               "container": "Container (.pytlock) speichern", "word": "verschlüsselt"}),
    ("en-US", {"lang": "en", "h1": "Time-locked file", "status": "No connection to the drand network",
               "container": "Save container (.pytlock)", "word": "encrypted"}),
    ("fr-FR", {"lang": "en", "h1": "Time-locked file", "status": "No connection to the drand network",
               "container": "Save container (.pytlock)", "word": "encrypted"}),
])
def test_page_runs_in_browser_language(tmp_path, fake_tle, tsa, lang, expect):
    src = tmp_path / "a.txt"
    src.write_text("x")
    dst = tmp_path / "a.tlock.html"
    core.encrypt_file(src, dst, QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1),
                      drand=FakeDrand(LATEST), tle=fake_tle, post=tsa.post, anchors=tsa.anchors,
                      self_decrypting=True)
    out = subprocess.run([NODE, str(ROOT / "tests" / "js" / "run_page.cjs"), str(dst), lang],
                         capture_output=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout)
    assert r["errors"] == []
    assert r["lang"] == expect["lang"]
    assert r["h1"] == expect["h1"]
    assert r["status"] == expect["status"]
    assert r["container"] == expect["container"]
    assert expect["word"] in r["size"]
    assert "<em>" in r["how1"]


def test_page_shows_label_as_plain_text(tmp_path, fake_tle, tsa):
    src = tmp_path / "a.txt"
    src.write_text("x")
    dst = tmp_path / "a.tlock.html"
    label = "Aufgabe <b>3</b> & Lösung"
    core.encrypt_file(src, dst, QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1),
                      drand=FakeDrand(LATEST), tle=fake_tle, post=tsa.post, anchors=tsa.anchors,
                      self_decrypting=True, label=label)
    for lang, head in (("de-DE", "Bezeichnung"), ("en-GB", "Label")):
        out = subprocess.run([NODE, str(ROOT / "tests" / "js" / "run_page.cjs"), str(dst), lang],
                             capture_output=True, encoding="utf-8", timeout=60)
        r = json.loads(out.stdout)
        assert r["errors"] == []
        assert r["label"] == label and r["labelHead"] == head
    # ohne Bezeichnung bleibt die Zeile verborgen
    dst2 = tmp_path / "b.tlock.html"
    core.encrypt_file(src, dst2, QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1),
                      drand=FakeDrand(LATEST), tle=fake_tle, post=tsa.post, anchors=tsa.anchors,
                      self_decrypting=True)
    out = subprocess.run([NODE, str(ROOT / "tests" / "js" / "run_page.cjs"), str(dst2), "de"],
                         capture_output=True, encoding="utf-8", timeout=60)
    assert json.loads(out.stdout)["label"] is None


def test_relay_box_only_without_connection(tmp_path, fake_tle, tsa):
    """Das Relay-Feld ist dezent: es erscheint nur, wenn keine Verbindung
    zustande kam (der Testlauf ist offline)."""
    src = tmp_path / "a.txt"
    src.write_text("x")
    dst = tmp_path / "a.tlock.html"
    core.encrypt_file(src, dst, QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1),
                      drand=FakeDrand(LATEST), tle=fake_tle, post=tsa.post, anchors=tsa.anchors,
                      self_decrypting=True)
    html = dst.read_text(encoding="utf-8")
    assert '<details id="relay-box" class="relay" hidden>' in html
    out = subprocess.run([NODE, str(ROOT / "tests" / "js" / "run_page.cjs"), str(dst), "de"],
                         capture_output=True, encoding="utf-8", timeout=60)
    r = json.loads(out.stdout)
    assert r["errors"] == [] and r["relayBox"] is True


def test_html_gets_configured_and_public_relays(tmp_path, fake_tle, tsa):
    import re
    from pytlock import drand, sfx
    src = tmp_path / "a.txt"
    src.write_text("x")
    dst = tmp_path / "a.tlock.html"
    d = FakeDrand(LATEST)
    d.relays = ["https://mein-relay.example/"]
    core.encrypt_file(src, dst, QUICKNET.round_time(LATEST + 50) - timedelta(seconds=1),
                      drand=d, tle=fake_tle, post=tsa.post, anchors=tsa.anchors,
                      self_decrypting=True)
    pins = json.loads(re.search(r'id="pytlock-pins">(.*?)</script>',
                                dst.read_text(encoding="utf-8")).group(1))
    assert pins["relays"][0] == "https://mein-relay.example/"
    assert pins["relays"][1:] == list(drand.DEFAULT_RELAYS)
    assert sfx.default_pins()["relays"] == list(drand.DEFAULT_RELAYS)
    assert sfx.default_pins(["https://api.drand.sh"])["relays"] == list(drand.DEFAULT_RELAYS)
