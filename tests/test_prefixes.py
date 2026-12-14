"""Kennzeichen-Tabelle (Prüfwert, Hinweis) und Ablageordner."""
import json

import pytest

from pytlock import archive, prefixes
from pytlock.config import Settings


@pytest.fixture
def st(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTLOCK_CONFIG", str(tmp_path / "cfg.json"))
    return Settings.load()


def test_check_value_roundtrip():
    c = prefixes.make_check("Jahrgang 2026")
    assert c.startswith("scrypt-v1$") and "Jahrgang" not in c
    assert prefixes.verify("Jahrgang 2026", c)
    assert prefixes.verify("Jahrgang 2026".replace("a", "a"), c)
    assert not prefixes.verify("Jahrgang 2025", c)
    assert not prefixes.verify("x", "kaputt")


def test_remember_and_problem(st, tmp_path):
    assert prefixes.problem(st, "fi-2026", "pw1") is None          # noch nichts bekannt
    assert prefixes.remember(st, "fi-2026", "pw1", "Jahrgang 2026")
    data = json.loads((tmp_path / "cfg.json").read_text())
    assert data["prefixes"]["fi-2026"]["hint"] == "Jahrgang 2026"
    assert "pw1" not in json.dumps(data)
    st2 = Settings.load()
    assert prefixes.hint_for(st2, "fi-2026") == "Jahrgang 2026"
    assert prefixes.problem(st2, "fi-2026", "pw1") is None
    assert "fi-2026" in prefixes.problem(st2, "fi-2026", "anders")
    # Prüfwert bleibt beim zweiten Mal (kein Überschreiben durch falsches Kennwort)
    assert not prefixes.remember(st2, "fi-2026", "anders", "Jahrgang 2026")
    # abschaltbar: je Kennzeichen und global
    st2.prefixes["fi-2026"]["check_on"] = False
    assert prefixes.problem(st2, "fi-2026", "anders") is None
    st2.prefixes["fi-2026"]["check_on"] = True
    st2.bind_password = False
    assert prefixes.problem(st2, "fi-2026", "anders") is None
    # ohne Kennzeichen oder Kennwort keine Prüfung
    assert prefixes.problem(st2, None, "x") is None


def test_archive_folder_and_series_numbering(st, tmp_path):
    assert archive.folder(st, "fi-2026") is None                    # nicht eingestellt
    st.archive_dir = str(tmp_path / "ablage")
    where = archive.folder(st, "FI 2026")
    assert where == tmp_path / "ablage" / "fi-2026"
    assert archive.folder(st, None) == tmp_path / "ablage" / "ohne-kennzeichen"
    st.archive_by_prefix = False
    assert archive.folder(st, "fi-2026") == tmp_path / "ablage"
    where.mkdir(parents=True)
    assert archive.next_series_stem(where, "fi-2026") == "fi-2026-serie-01"
    (where / "fi-2026-serie-01.pytlock-serie").write_text("{}")
    (where / "fi-2026-serie-01-liste.pdf").write_text("x")
    (where / "fi-2026-serie-03.ics").write_text("x")
    assert archive.next_series_stem(where, "fi-2026") == "fi-2026-serie-02"
    assert archive.next_series_stem(where, None) == "serie-serie-01"


def test_archive_risk(tmp_path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "loesungen").mkdir()
    assert "Git" in archive.risk(repo / "loesungen" / "beleg.pdf", [])
    out = tmp_path / "out"
    out.mkdir()
    assert archive.risk(out / "beleg.pdf", [out]) is not None
    safe = tmp_path / "ablage"
    safe.mkdir()
    assert archive.risk(safe / "beleg.pdf", [out]) is None
