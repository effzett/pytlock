"""Rückwärtskompatibilität: eingefrorene Container früherer pytlock-Versionen
(tests/fixtures/golden, erzeugt mit tests/golden_make.py) müssen von JEDER
künftigen Version gelesen, geprüft und entschlüsselt werden können.

Diese Dateien niemals neu erzeugen oder ändern. Neue Formatversionen bekommen
zusätzliche Dateien; die alten bleiben.
"""
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from pytlock import core
from pytlock.tle import Tle
from testtsa import TestTSA

HERE = Path(__file__).parent
GOLDEN = HERE / "fixtures" / "golden"
EXPECTED = json.loads((GOLDEN / "expected.json").read_text(encoding="utf-8"))
CASES = sorted(EXPECTED["files"])


@pytest.fixture
def testnet(monkeypatch):
    """Die Referenzdateien gehören zum lokalen Test-drand, nicht zu quicknet."""
    from test_sfx_interop import CHAIN
    monkeypatch.setattr(core, "QUICKNET", CHAIN)
    return CHAIN


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_all_supported_versions_are_covered():
    versions = {e["version"] for e in EXPECTED["files"].values()}
    assert versions == {core.FORMAT_VERSION, core.FORMAT_VERSION_PASSWORD}


@pytest.mark.parametrize("name", CASES)
def test_golden_inspect(name, testnet):
    """Metadaten, Zeitstempel und Chiffrat-Hash – ohne tle und ohne Netz."""
    exp = EXPECTED["files"][name]
    info = core.inspect(GOLDEN / name, anchors=TestTSA().anchors)
    assert info.meta["version"] == exp["version"]
    assert info.round == EXPECTED["round"]
    assert info.payload_hash_ok is True
    assert len(info.stamps) == 2 and not info.stamp_errors
    assert {s.covers for s in info.stamps} == {"payload", "commitment"}
    assert info.meta.get("label") == exp.get("label")
    assert info.password_required == ("password" in exp)
    assert info.password_hint == exp.get("hint")


@pytest.mark.parametrize("name", CASES)
def test_golden_decrypt_with_pytlock(name, testnet, tmp_path):
    from test_sfx_interop import FakeChainDrand, FakeDrandServer, _real_tle
    exp = EXPECTED["files"][name]
    server = FakeDrandServer()
    server.latest = EXPECTED["round"]
    try:
        tle = Tle(command=_real_tle(), network=server.url)
        if "password" in exp:
            with pytest.raises(core.WrongPasswordError):
                core.decrypt_file(GOLDEN / name, tmp_path, drand=FakeChainDrand(server),
                                  tle=tle, password="falsch")
        r = core.decrypt_file(GOLDEN / name, tmp_path, drand=FakeChainDrand(server), tle=tle,
                              anchors=TestTSA().anchors, password=exp.get("password"))
    finally:
        server.close()
    assert r.original_name == exp["name"]
    if exp["kind"] == "folder":
        got = {p.relative_to(r.output).as_posix(): _sha(p)
               for p in sorted(r.output.rglob("*")) if p.is_file()}
        assert got == exp["files"]
    else:
        assert _sha(r.output) == exp["sha256"]


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
@pytest.mark.parametrize("name", [n for n in CASES if n.endswith(".tlock.html")])
def test_golden_html_page_code(name, tmp_path):
    """Der damals eingebettete Seiten-Code entschlüsselt weiterhin."""
    from test_sfx_interop import FakeDrandServer, _real_tle
    _real_tle()                                    # gleiche Voraussetzungen wie interop
    exp = EXPECTED["files"][name]
    server = FakeDrandServer()
    server.latest = EXPECTED["round"]
    env = dict(os.environ)
    env.pop("PYTLOCK_TEST_PW", None)
    if "password" in exp:
        env["PYTLOCK_TEST_PW"] = exp["password"]
    out = tmp_path / "out.bin"
    try:
        p = subprocess.run(["node", str(HERE / "js" / "run_sfx.cjs"), str(GOLDEN / name),
                            str(out), server.url],
                           capture_output=True, text=True, encoding="utf-8", timeout=120, env=env)
    finally:
        server.close()
    assert p.returncode == 0, p.stderr
    res = json.loads(p.stdout.strip().splitlines()[-1])
    assert res["ok"], res
    assert res["filename"] == exp["name"]
    assert _sha(out) == exp["sha256"]
