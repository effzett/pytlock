"""Kennwortschicht in der HTML-Seite: der eingebettete JavaScript-Code
entschlüsselt, was pytlock/agepw.py erzeugt (zwei unabhängige Umsetzungen)."""
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from pytlock import agepw

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
HERE = Path(__file__).parent
SFX = Path(agepw.__file__).parent / "data" / "sfx"


def _js(tmp_path, data: bytes, pw: str) -> dict:
    f = tmp_path / "x.age"
    f.write_bytes(data)
    p = tmp_path / "pw"
    p.write_text(pw, encoding="utf-8")
    r = subprocess.run(["node", str(HERE / "js" / "run_age.cjs"), str(SFX / "tlock-bundle.js"),
                        str(SFX / "sfx-core.js"), str(f), str(p)],
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("size", [0, 1, agepw.CHUNK, agepw.CHUNK + 1, 3 * agepw.CHUNK + 9])
def test_page_code_decrypts_python_output(tmp_path, size):
    data = os.urandom(size)
    ct = agepw.encrypt_bytes(data, "Jahrgang 2026 – äöü", log_n=10)
    res = _js(tmp_path, ct, "Jahrgang 2026 – äöü")
    assert res == {"ok": True, "sha256": hashlib.sha256(data).hexdigest(), "size": size}


def test_page_code_nfc_and_wrong_password(tmp_path):
    ct = agepw.encrypt_bytes(b"x", "Grüße", log_n=10)
    assert _js(tmp_path, ct, "Grüße")["ok"]                 # NFD-Eingabe
    res = _js(tmp_path, ct, "falsch")
    assert res["ok"] is False and res["code"] == "wrongPassword"


def test_page_code_rejects_tampering(tmp_path):
    ct = bytearray(agepw.encrypt_bytes(os.urandom(agepw.CHUNK + 5), "pw", log_n=10))
    ct[-2] ^= 1
    res = _js(tmp_path, bytes(ct), "pw")
    assert res["ok"] is False and res["code"] == "ageBad"
    res = _js(tmp_path, bytes(ct[:-(5 + 16)]), "pw")             # Endmarke fehlt
    assert res["ok"] is False and res["code"] == "ageBad"


def test_page_code_default_work_factor(tmp_path):
    """age-Standardaufwand (2^18) muss im Seiten-Code gehen (Speicher, Dauer)."""
    ct = agepw.encrypt_bytes(b"inhalt", "pw", log_n=18)
    assert _js(tmp_path, ct, "pw")["ok"]
