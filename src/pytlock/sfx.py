"""Selbstentschlüsselnde HTML-Datei (pytlock-SFX).

Aus einem pytlock-Container wird eine einzelne HTML-Datei, die in jedem
aktuellen Browser geöffnet werden kann. Sie enthält:

- den unveränderten Container (Base64) – mit pytlock und `tle` weiter prüfbar,
- die gebündelte JavaScript-Bibliothek tlock-js (drand, Referenz für Browser),
- eine kleine Oberfläche (data/sfx/template.html, Logik in sfx-core.js).

Chain-Hash und öffentlicher Schlüssel des drand-Netzes werden fest
eingetragen (pins). Die Seite akzeptiert nur Container dieses Netzes und
prüft jede Runden-Signatur dagegen.

Grenze: Der Browser hält die Datei vollständig im Speicher. Deshalb ist die
Größe der Quelldatei begrenzt (MAX_SOURCE_SIZE).
"""
from __future__ import annotations

import base64
import json
import re
from importlib import resources
from pathlib import Path
from typing import BinaryIO

from . import __version__
from .drand import DEFAULT_RELAYS, QUICKNET

SUFFIX = ".tlock.html"
# Gemessen (Node, gleicher Seitencode): Spitzenbedarf ca. 40-fache Dateigröße
# (10 MB -> 0,5 GB, 50 MB -> 2,2 GB). 20 MB bleiben bei rund 1 GB und damit
# auch auf Tablets im Rahmen. Für .pytlock-Dateien gilt keine Grenze.
MAX_SOURCE_SIZE = 20 * 1024 * 1024
GENERATOR = b'<meta name="generator" content="pytlock-sfx">'
_START = b'<script type="application/octet-stream" id="pytlock-container">'
_END = b"</script>"
_CHUNK = 57 * 1024  # Vielfaches von 3 -> Base64 ohne Füllzeichen in der Mitte


class SfxError(Exception):
    pass


def default_pins(relays: list[str] | tuple[str, ...] | None = None) -> dict:
    return {
        "chainHash": QUICKNET.chain_hash,
        "publicKey": QUICKNET.public_key,
        "relays": list(relays or DEFAULT_RELAYS),
    }


def _asset(name: str) -> str:
    return (resources.files("pytlock") / "data" / "sfx" / name).read_text(encoding="utf-8")


def _icon_svg() -> str:
    svg = _asset("icon.svg")
    return svg[svg.index("<svg"):]


def check_size(src_size: int) -> None:
    if src_size > MAX_SOURCE_SIZE:
        raise SfxError(
            f"Die Datei ist zu groß für eine selbstentschlüsselnde HTML-Datei "
            f"({src_size / 1048576:.1f} MB, höchstens {MAX_SOURCE_SIZE // 1048576} MB). "
            "Der Browser müsste sie vollständig im Speicher halten. "
            "Bitte ohne den Schalter „Selbstentschlüsselnd“ als normale .pytlock-Datei "
            "verschlüsseln; dafür gibt es keine Größengrenze.")


def build_parts(pins: dict | None = None, connect: str = "https:") -> tuple[bytes, bytes]:
    """Liefert (Kopf, Ende) der HTML-Datei; dazwischen gehört der Base64-Container."""
    tpl = _asset("template.html")
    pins_json = json.dumps(pins or default_pins(), separators=(",", ":"))
    # Kleine Platzhalter zuerst, große Bibliotheken zuletzt (deren Inhalt wird
    # nicht mehr nach Platzhaltern durchsucht).
    tpl = (tpl.replace("@@VERSION@@", __version__)
              .replace("@@CONNECT@@", connect)
              .replace("@@PINS@@", pins_json.replace("</", "<\\/"))
              .replace("@@ICON@@", _icon_svg()))
    for marker, name in (("/*@@TLOCKJS@@*/", "tlock-bundle.js"), ("/*@@CORE@@*/", "sfx-core.js")):
        code = _asset(name)
        if "</script" in code.lower():
            raise SfxError(f"{name} enthält '</script' und kann nicht eingebettet werden")
        head, sep, tail = tpl.partition(marker)
        if not sep:
            raise SfxError(f"Vorlage ohne Platzhalter {marker}")
        tpl = head + code + tail
    head, sep, tail = tpl.partition("@@CONTAINER@@")
    if not sep:
        raise SfxError("Vorlage ohne Platzhalter @@CONTAINER@@")
    return head.encode("utf-8"), tail.encode("utf-8")


def write_html(container: BinaryIO, out: BinaryIO, *, pins: dict | None = None,
               connect: str = "https:") -> None:
    head, tail = build_parts(pins, connect)
    out.write(head)
    while block := container.read(_CHUNK):
        out.write(base64.encodebytes(block))  # Zeilen à 76 Zeichen
    out.write(tail)


def wrap(container_path: Path, out_path: Path, *, pins: dict | None = None,
         connect: str = "https:") -> Path:
    with open(container_path, "rb") as fin, open(out_path, "wb") as fout:
        write_html(fin, fout, pins=pins, connect=connect)
    return out_path


def is_sfx(path: Path) -> bool:
    try:
        with open(path, "rb") as fh:
            return GENERATOR in fh.read(4096)
    except OSError:
        return False


def extract(path: Path, dst: BinaryIO, chunk_size: int = 1024 * 1024) -> int:
    """Schreibt den eingebetteten Container nach dst; liefert die Anzahl Bytes.

    Liest blockweise: Der Speicherbedarf hängt nicht von der Dateigröße ab.
    """
    with open(path, "rb") as fh:
        head = fh.read(4096)
        if GENERATOR not in head:
            raise SfxError("Keine selbstentschlüsselnde pytlock-Datei")

        # 1. Anfangsmarke suchen (kann über eine Blockgrenze reichen)
        buf = head
        while (start := buf.find(_START)) < 0:
            block = fh.read(chunk_size)
            if not block:
                raise SfxError("Kein eingebetteter Container gefunden")
            buf = buf[-(len(_START) - 1):] + block
        buf = buf[start + len(_START):]

        # 2. Base64 bis zur Endmarke blockweise dekodieren
        total = 0
        pending = b""          # Base64-Zeichen, die noch kein Vielfaches von 4 sind
        done = False
        while True:
            end = buf.find(_END)
            if end >= 0:
                data, done = buf[:end], True
            else:
                # Ende der Marke könnte am Blockende angeschnitten sein
                keep = len(_END) - 1
                data, buf = buf[:-keep] if len(buf) > keep else b"", buf[-keep:]
            pending += re.sub(rb"\s+", b"", data)
            cut = len(pending) - len(pending) % 4 if not done else len(pending)
            if cut:
                try:
                    raw = base64.b64decode(pending[:cut], validate=True)
                except ValueError as exc:
                    raise SfxError(f"Eingebetteter Container defekt: {exc}") from exc
                dst.write(raw)
                total += len(raw)
                pending = pending[cut:]
            if done:
                break
            block = fh.read(chunk_size)
            if not block:
                raise SfxError("Eingebetteter Container unvollständig")
            buf += block
    if total == 0:
        raise SfxError("Eingebetteter Container ist leer")
    return total
