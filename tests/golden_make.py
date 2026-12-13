"""Erzeugt die eingefrorenen Referenz-Container in tests/fixtures/golden/.

NUR EINMAL PRO NEUER FORMATVERSION AUSFÜHREN – vorhandene Dateien werden nie
überschrieben. Die Dateien belegen, dass jede künftige pytlock-Version alle
früher erzeugten Container noch lesen kann (tests/test_golden.py).

Aufruf (echtes tle nötig):  python tests/golden_make.py
Netz: lokales Test-drand (fixtures/fakenet.json), Runde 1001; Zeitstempel von
der Test-TSA (fixtures/test-tsa.pem, gültig bis 2036; geprüft wird zum genTime).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

from pytlock import __version__, core, sfx  # noqa: E402
from pytlock.tle import Tle, find_tle  # noqa: E402
from test_sfx_interop import CHAIN, NET, FakeChainDrand, FakeDrandServer  # noqa: E402
from testtsa import TestTSA  # noqa: E402

GOLDEN = HERE / "fixtures" / "golden"
ROUND = 1001
PASSWORD = "Jahrgang-2026 äöü"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main() -> int:
    GOLDEN.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="pytlock-golden-"))
    # Quellen (deterministisch)
    text = "Lösung Aufgabe 3\nAntwort: 42\n".encode("utf-8")
    f1 = work / "Lösung Aufgabe 3.txt"
    f1.write_bytes(text)
    blob = bytes((i * 31 + 7) % 251 for i in range(70_000))      # > 64 KiB (zwei age-Chunks)
    f2 = work / "loesung-jahrgang.bin"
    f2.write_bytes(blob)
    d = work / "Loesungen"
    (d / "teil b").mkdir(parents=True, exist_ok=True)
    (d / "a.c").write_text("int main(void) { return 0; }\n", encoding="utf-8")
    (d / "teil b" / "b.txt").write_text("Teil B\n", encoding="utf-8")

    server = FakeDrandServer()
    server.latest = ROUND
    tsa = TestTSA()
    tle = Tle(command=find_tle(), network=server.url)
    pins = {"chainHash": NET["chain_hash"], "publicKey": NET["public_key"], "relays": [server.url]}
    target = CHAIN.round_time(ROUND)
    expected = {"created_by": f"pytlock {__version__}", "round": ROUND, "files": {}}

    def make(name, src, *, html=False, **kw):
        out = GOLDEN / name
        if out.exists():
            print("vorhanden, bleibt:", out.name)
            return
        container = work / (name + ".container")
        core.encrypt_file(src, container, target, drand=FakeChainDrand(server), tle=tle,
                          post=tsa.post, anchors=tsa.anchors, allow_past=True, **kw)
        if html:
            page = work / (name + ".page")
            sfx.wrap(container, page, pins=pins, connect="http://127.0.0.1:*")
            shutil.copyfile(page, out)
        else:
            shutil.copyfile(container, out)
        print("erzeugt:", out.name)

    cases = [
        ("v1-file.pytlock", f1, {"label": "Aufgabe 3"}),
        ("v1-folder.pytlock", d, {}),
        ("v2-password.pytlock", f2, {"password": PASSWORD, "password_hint": "fi-2026"}),
        ("v1-file.tlock.html", f1, {"label": "Aufgabe 3", "html": True}),
        ("v2-password.tlock.html", f2, {"password": PASSWORD, "password_hint": "fi-2026",
                                         "html": True}),
    ]
    for name, src, kw in cases:
        make(name, src, **kw)
        entry = {"version": 2 if "password" in kw else 1}
        if "password" in kw:
            entry.update(password=PASSWORD, hint=kw["password_hint"])
        if src.is_dir():
            entry["kind"] = "folder"
            entry["name"] = src.name
            entry["files"] = {p.relative_to(src).as_posix(): _sha(p.read_bytes())
                              for p in sorted(src.rglob("*")) if p.is_file()}
        else:
            entry["kind"] = "file"
            entry["name"] = src.name
            entry["sha256"] = _sha(src.read_bytes())
        if kw.get("label"):
            entry["label"] = kw["label"]
        expected["files"][name] = entry
    exp = GOLDEN / "expected.json"
    if not exp.exists():
        exp.write_text(json.dumps(expected, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
