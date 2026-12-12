"""Live-Tests gegen das echte drand-Netz, echte TSAs und das echte tle-Binary.

Aufruf:  pytest -m live
Voraussetzung: Netz, tle im PATH oder PYTLOCK_TLE gesetzt.
"""
import shutil
import subprocess
import zipfile
from datetime import datetime, timedelta, timezone

import certifi
import pytest

from pytlock import core, tsa
from pytlock.config import Settings
from pytlock.drand import QUICKNET

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def st():
    return Settings.load()


def test_drand_chain_matches_pin(st):
    d = st.drand()
    assert d.verify_chain() is QUICKNET
    latest = d.latest_round()
    # Plausibilität: Rundennummer passt zur Wanduhr (±1 h)
    assert abs(QUICKNET.round_at(datetime.now(timezone.utc)) - latest) < 1200


def test_roundtrip_against_past_round(tmp_path, st):
    d = st.drand()
    d.verify_chain()
    target = QUICKNET.round_time(d.latest_round() - 3)
    src = tmp_path / "live.txt"
    src.write_bytes(b"pytlock live test\n" * 1000)
    dst = tmp_path / "live.pytlock"
    res = core.encrypt_file(src, dst, target, drand=d, tle=st.tle(), tsas=st.tsas,
                            allow_past=True)
    assert all(s.info.chain_verified for s in res.stamps)
    out = tmp_path / "o"
    out.mkdir()
    r = core.decrypt_file(dst, out, drand=st.drand(), tle=st.tle())
    assert r.output.read_bytes() == src.read_bytes()

    # Interoperabilität: payload.age mit dem nackten tle entschlüsseln
    with zipfile.ZipFile(dst) as zf:
        zf.extractall(tmp_path / "x")
    tle_cmd = st.tle().command
    p = subprocess.run(tle_cmd + ["-d", "-o", str(tmp_path / "raw.txt"),
                                  str(tmp_path / "x" / core.PAYLOAD)], capture_output=True)
    assert p.returncode == 0, p.stderr
    assert (tmp_path / "raw.txt").read_bytes() == src.read_bytes()

    # externe Prüfung des Zeitstempels mit openssl
    if shutil.which("openssl"):
        cafile = tmp_path / "anchors.pem"
        from cryptography.hazmat.primitives.serialization import Encoding
        cafile.write_bytes(b"".join(c.public_bytes(Encoding.PEM) for c in tsa.load_anchors()))
        v = subprocess.run(["openssl", "ts", "-verify", "-in", str(tmp_path / "x" / core.PAYLOAD_TSR),
                            "-data", str(tmp_path / "x" / core.PAYLOAD), "-CAfile", str(cafile)],
                           capture_output=True, text=True)
        ver = subprocess.run(["openssl", "version"], capture_output=True, text=True).stdout.strip()
        tsas = ", ".join(f"{s.info.tsa_subject} -> {s.info.anchor_subject}" for s in res.stamps)
        assert "Verification: OK" in v.stdout, f"{ver} | {tsas}\n{v.stdout}{v.stderr}"


def test_future_round_is_locked(tmp_path, st):
    src = tmp_path / "f.txt"
    src.write_bytes(b"zukunft")
    dst = tmp_path / "f.pytlock"
    core.encrypt_file(src, dst, datetime.now(timezone.utc) + timedelta(hours=1),
                      drand=st.drand(), tle=st.tle(), tsas=st.tsas)
    with pytest.raises(core.NotYet) as ei:
        core.decrypt_file(dst, tmp_path, drand=st.drand(), tle=st.tle())
    assert 3000 < ei.value.remaining_seconds <= 3610


def test_tle_itself_refuses_early(tmp_path, st):
    """Ohne pytlock-Vorprüfung: tle selbst liefert vor der Runde nichts."""
    d = st.drand()
    tle = st.tle()
    ct = tle.encrypt_bytes(b"x", d.latest_round() + 1000)
    from pytlock.tle import TooEarly
    with pytest.raises(TooEarly):
        tle.decrypt_bytes(ct)


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
def test_self_decrypting_html_against_real_drand(tmp_path, st):
    """Echtes quicknet: tle verschlüsselt, der Seitencode (tlock-js) entschlüsselt."""
    import json
    from pathlib import Path
    from pytlock import sfx
    d = st.drand()
    d.verify_chain()
    target = QUICKNET.round_time(d.latest_round() - 3)
    src = tmp_path / "loesung.txt"
    src.write_bytes(b"pytlock html live\n" * 500)
    dst = tmp_path / ("x" + sfx.SUFFIX)
    core.encrypt_file(src, dst, target, drand=d, tle=st.tle(), tsas=st.tsas,
                      allow_past=True, self_decrypting=True)
    runner = Path(__file__).parent / "js" / "run_sfx.cjs"
    p = subprocess.run(["node", str(runner), str(dst), str(tmp_path / "out")],
                       capture_output=True, text=True, encoding="utf-8", timeout=180)
    res = json.loads(p.stdout.strip().splitlines()[-1])
    assert res["ok"] and res["ready"], res
    assert res["filename"] == "loesung.txt"
    assert (tmp_path / "out").read_bytes() == src.read_bytes()


def _relay_report():
    """Je Relay: liefert es quicknet, und darf eine lokal geöffnete HTML-Datei
    (Origin: null) die Antwort lesen?"""
    import json
    import ssl
    import urllib.request
    from pytlock.drand import DEFAULT_RELAYS
    ctx = ssl.create_default_context(cafile=certifi.where())
    rows = {}
    for relay in DEFAULT_RELAYS:
        url = f"{relay}{QUICKNET.chain_hash}/info"
        req = urllib.request.Request(url, headers={"Origin": "null", "User-Agent": "pytlock-test"})
        try:
            with urllib.request.urlopen(req, timeout=15, context=ctx) as r:
                info = json.loads(r.read())
                acao = r.headers.get("Access-Control-Allow-Origin")
            rows[relay] = (info.get("public_key") == QUICKNET.public_key, acao)
        except Exception as exc:  # noqa: BLE001
            rows[relay] = (False, f"Fehler: {exc}")
    return rows


def test_relays_serve_quicknet_with_cors():
    rows = _relay_report()
    print("\nRelay-Prüfung:")
    for relay, (ok, acao) in rows.items():
        print(f"  {relay:45s} quicknet={'ja' if ok else 'NEIN'}  CORS={acao}")
    usable = [r for r, (ok, acao) in rows.items() if ok and acao in ("*", "null")]
    # Die beiden bewährten müssen gehen; von den übrigen reicht, was geht –
    # die Seite fragt parallel, ein ausfallendes Relay schadet nicht.
    assert "https://api.drand.sh/" in usable and "https://drand.cloudflare.com/" in usable, rows
