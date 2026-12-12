"""Misst, wie FreeTSA (und DigiCert) auf Zeitstempel-Anfragen reagieren.

Aufruf im Projektordner:  .venv/bin/python scripts/diag_tsa_timing.py
Prüft: DNS (IPv4/IPv6), TCP-Verbindung je Adresse, dann mehrere Anfragen
direkt hintereinander und mit Pause – mit genauer Fehlerursache.
"""
import hashlib
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import certifi  # noqa: E402

from pytlock import tsa  # noqa: E402

CTX = ssl.create_default_context(cafile=certifi.where())


def post(url: str, body: bytes, timeout: float = 30.0):
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/timestamp-query",
        "Accept": "application/timestamp-reply", "User-Agent": "pytlock"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            data = r.read()
            return f"OK   {time.time() - t0:5.1f}s  HTTP {r.status}, {len(data)} Bytes"
    except urllib.error.HTTPError as e:
        return f"FEHL {time.time() - t0:5.1f}s  HTTP {e.code} {e.reason}"
    except urllib.error.URLError as e:
        return f"FEHL {time.time() - t0:5.1f}s  {type(e.reason).__name__}: {e.reason}"
    except Exception as e:  # noqa: BLE001
        return f"FEHL {time.time() - t0:5.1f}s  {type(e).__name__}: {e}"


def tcp(host: str, port: int):
    for fam, name in ((socket.AF_INET, "IPv4"), (socket.AF_INET6, "IPv6")):
        try:
            addrs = sorted({a[4][0] for a in socket.getaddrinfo(host, port, fam)})
        except socket.gaierror:
            print(f"   {name}: keine Adresse")
            continue
        for a in addrs:
            t0 = time.time()
            try:
                socket.create_connection((a, port), timeout=10).close()
                print(f"   {name} {a}: TCP ok in {time.time() - t0:.2f}s")
            except OSError as e:
                print(f"   {name} {a}: TCP FEHLER nach {time.time() - t0:.1f}s ({e})")


for t in tsa.DEFAULT_TSAS:
    url = t["url"]
    host = url.split("/")[2]
    port = 443 if url.startswith("https") else 80
    print(f"\n== {t['name']}  {url}")
    tcp(host, port)
    print("   6 Anfragen direkt hintereinander:")
    for i in range(6):
        body, _ = tsa.build_request(hashlib.sha256(f"diag {i}".encode()).digest())
        print(f"     {i + 1}: {post(url, body)}")
    print("   3 Anfragen mit 3 s Pause:")
    for i in range(3):
        time.sleep(3)
        body, _ = tsa.build_request(hashlib.sha256(f"pause {i}".encode()).digest())
        print(f"     {i + 1}: {post(url, body)}")
