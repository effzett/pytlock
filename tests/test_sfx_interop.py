"""Echter Durchlauf: tle verschlüsselt, die HTML-Datei entschlüsselt mit tlock-js.

Statt des echten drand-Netzes läuft ein lokales Test-drand mit eigenem
BLS-Schlüssel (tests/fixtures/fakenet.json). tle und tlock-js sprechen es über
HTTP an und prüfen die Runden-Signaturen gegen dessen öffentlichen Schlüssel.
Braucht: node im PATH und ein echtes tle-Binary (sonst übersprungen).
"""
import json
import os
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from pytlock import core, sfx
from pytlock.drand import ChainInfo
from pytlock.tle import Tle, TleNotFound, find_tle

HERE = Path(__file__).parent
NET = json.loads((HERE / "fixtures" / "fakenet.json").read_text())
CHAIN = ChainInfo(chain_hash=NET["chain_hash"], public_key=NET["public_key"],
                  period=NET["period"], genesis_time=NET["genesis_time"],
                  scheme=NET["scheme"], beacon_id=NET["beacon_id"])


def _real_tle() -> list[str]:
    try:
        cmd = find_tle()
    except TleNotFound:
        pytest.skip("kein tle-Binary")
    if "fake_tle" in " ".join(cmd):
        pytest.skip("nur Fake-tle vorhanden")
    return cmd


pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


class FakeDrandServer:
    def __init__(self):
        self.latest = 1001
        srv = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, obj, code=200):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):  # noqa: N802
                parts = self.path.split("?")[0].strip("/").split("/")
                if parts and parts[0] == NET["chain_hash"]:
                    parts = parts[1:]
                if parts == ["chains"]:
                    return self._send([NET["chain_hash"]])
                if parts == ["info"]:
                    return self._send({
                        "public_key": NET["public_key"], "period": NET["period"],
                        "genesis_time": NET["genesis_time"], "hash": NET["chain_hash"],
                        "groupHash": "00" * 32, "schemeID": NET["scheme"],
                        "metadata": {"beaconID": NET["beacon_id"]}})
                if len(parts) == 2 and parts[0] == "public":
                    r = srv.latest if parts[1] == "latest" else int(parts[1])
                    beacon = NET["rounds"].get(str(r))
                    if beacon and r <= srv.latest:
                        return self._send(beacon)
                    return self._send({"error": "round not yet available"}, 404)
                self._send({"error": "not found"}, 404)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


class FakeChainDrand:
    def __init__(self, server: FakeDrandServer):
        self.server = server
        self.active_relay = server.url

    def verify_chain(self):
        return CHAIN

    def latest_round(self):
        return self.server.latest


@pytest.fixture
def server():
    s = FakeDrandServer()
    yield s
    s.close()


def _make_html(tmp_path, server, tsa, data: bytes, round_no: int, pins=None, **kw) -> Path:
    tle = Tle(command=_real_tle(), network=server.url)
    src = tmp_path / "Lösung Aufgabe 3.pdf"
    src.write_bytes(data)
    container = tmp_path / "c.pytlock"
    core.encrypt_file(src, container, CHAIN.round_time(round_no), drand=FakeChainDrand(server),
                      tle=tle, post=tsa.post, anchors=tsa.anchors, allow_past=True, **kw)
    html = tmp_path / ("c" + sfx.SUFFIX)
    pins = pins or {"chainHash": NET["chain_hash"], "publicKey": NET["public_key"],
                    "relays": [server.url]}
    sfx.wrap(container, html, pins=pins, connect="http://127.0.0.1:*")
    return html


def _run_node(html: Path, out: Path, password: str | None = None) -> dict:
    env = dict(os.environ)
    env.pop("PYTLOCK_TEST_PW", None)
    if password:
        env["PYTLOCK_TEST_PW"] = password
    p = subprocess.run(["node", str(HERE / "js" / "run_sfx.cjs"), str(html), str(out)],
                       capture_output=True, text=True, encoding="utf-8", timeout=120, env=env)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip().splitlines()[-1])


def test_tle_ciphertext_decrypts_in_page_code(tmp_path, server, tsa):
    data = os.urandom(300_000) + b"\n\r\n\x00---\n" * 100  # binär, mit Zeilenumbrüchen
    html = _make_html(tmp_path, server, tsa, data, round_no=1000)
    res = _run_node(html, tmp_path / "out.bin")
    assert res["ok"], res
    assert res["ready"] and res["payloadOk"]
    assert res["filename"] == "Lösung Aufgabe 3.pdf"
    assert (tmp_path / "out.bin").read_bytes() == data


def test_page_reports_remaining_time_from_network(tmp_path, server, tsa):
    html = _make_html(tmp_path, server, tsa, b"spaeter\n", round_no=1001)
    server.latest = 999
    res = _run_node(html, tmp_path / "out.bin")
    assert res["ok"], res
    assert res["ready"] is False
    assert res["remaining"] == 2 * NET["period"]
    assert not (tmp_path / "out.bin").exists()


def test_wrong_public_key_is_refused(tmp_path, server, tsa):
    pins = {"chainHash": NET["chain_hash"], "publicKey": "ab" * 96, "relays": [server.url]}
    html = _make_html(tmp_path, server, tsa, b"x", round_no=1000, pins=pins)
    res = _run_node(html, tmp_path / "out.bin")
    assert not res["ok"]
    assert "drand" in res["error"]


def test_foreign_network_container_is_refused(tmp_path, server, tsa):
    pins = {"chainHash": "00" * 32, "publicKey": NET["public_key"], "relays": [server.url]}
    html = _make_html(tmp_path, server, tsa, b"x", round_no=1000, pins=pins)
    res = _run_node(html, tmp_path / "out.bin")
    assert not res["ok"]
    assert "Chain-Hash" in res["error"]


def test_dead_and_hanging_relays_do_not_block(tmp_path, server, tsa):
    """Die Seite fragt alle Relays gleichzeitig: ein abgelehntes und ein
    hängendes Relay vor dem funktionierenden kosten keine Wartezeit."""
    import socket
    import time
    hang = socket.socket()
    hang.bind(("127.0.0.1", 0))
    hang.listen(8)                       # nimmt Verbindungen an, antwortet nie
    dead = socket.socket()
    dead.bind(("127.0.0.1", 0))
    dead_port = dead.getsockname()[1]
    dead.close()                         # Port frei: Verbindung wird abgelehnt
    try:
        pins = {"chainHash": NET["chain_hash"], "publicKey": NET["public_key"],
                "relays": [f"http://127.0.0.1:{hang.getsockname()[1]}/",
                           f"http://127.0.0.1:{dead_port}/", server.url]}
        html = _make_html(tmp_path, server, tsa, b"parallel\n", round_no=1000, pins=pins)
        t0 = time.time()
        res = _run_node(html, tmp_path / "out.bin")
        assert res["ok"], res
        assert time.time() - t0 < 20
        assert (tmp_path / "out.bin").read_bytes() == b"parallel\n"
    finally:
        hang.close()


def test_password_container_in_page_code(tmp_path, server, tsa):
    data = os.urandom(150_000)
    html = _make_html(tmp_path, server, tsa, data, 1001, password="Kurs-2026", password_hint="fi")
    res = _run_node(html, tmp_path / "out.bin")                     # ohne Kennwort
    assert res["ok"] is False and res["code"] == "needPassword"
    assert res["needsPassword"] is True and res["hint"] == "fi"
    res = _run_node(html, tmp_path / "out.bin", password="falsch")
    assert res["ok"] is False and res["code"] == "wrongPassword"
    res = _run_node(html, tmp_path / "out.bin", password="Kurs-2026")
    assert res["ok"], res
    assert (tmp_path / "out.bin").read_bytes() == data
