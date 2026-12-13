"""age-Kennwortverschlüsselung (scrypt-Empfänger), streamend.

Spezifikation: https://c2sp.org/age (age-encryption.org/v1). Erzeugte Dateien
sind mit dem Referenz-`age` (`age -d`) entschlüsselbar und umgekehrt.

Aufbau einer Datei:

    age-encryption.org/v1
    -> scrypt <Salt, 16 Byte, Base64 ohne Padding> <log2 N>
    <Base64 des umhüllten Dateischlüssels, 32 Byte>
    --- <Base64 HMAC-SHA-256 über den Kopf bis einschließlich "---">
    <16 Byte Nonce><Chunks: je 64 KiB Klartext, ChaCha20-Poly1305>

Das Kennwort wird vor der Verwendung in Unicode-NFC gebracht (gleiche
Eingabe auf macOS, Windows und im Browser ergibt dieselben Bytes).
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import io
import os
import re
import unicodedata
from typing import BinaryIO, Callable, Iterable

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

VERSION_LINE = b"age-encryption.org/v1"
SCRYPT_LABEL = b"age-encryption.org/v1/scrypt"
CHUNK = 64 * 1024
TAG = 16
ENC_CHUNK = CHUNK + TAG
LOG_N = 18                 # Standard von age (≈ 256 MB Speicher, ~1 s)
MAX_LOG_N = 22             # Obergrenze beim Entschlüsseln (wie age)
_MAX_HEADER = 16 * 1024

Hook = Callable[[bytes], None]


class AgeError(Exception):
    """Keine gültige age-Kennwortdatei oder beschädigt."""


class WrongPassword(AgeError):
    """Das Kennwort passt nicht."""


# --------------------------------------------------------------------------
# Hilfen
# --------------------------------------------------------------------------

def _b64(data: bytes) -> bytes:
    return base64.b64encode(data).rstrip(b"=")


def _unb64(s: bytes, size: int | None = None) -> bytes:
    """Base64 ohne Padding, kanonisch (wie age es verlangt)."""
    if not re.fullmatch(rb"[A-Za-z0-9+/]*", s):
        raise AgeError("ungültiges Base64")
    try:
        out = base64.b64decode(s + b"=" * (-len(s) % 4), validate=True)
    except binascii.Error as exc:
        raise AgeError("ungültiges Base64") from exc
    if _b64(out) != s or (size is not None and len(out) != size):
        raise AgeError("Base64 nicht kanonisch")
    return out


def _hkdf(ikm: bytes, salt: bytes, info: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=salt or None,
                info=info).derive(ikm)


def _password_bytes(password: str) -> bytes:
    if not password:
        raise ValueError("leeres Kennwort")
    return unicodedata.normalize("NFC", password).encode("utf-8")


def _scrypt(password: bytes, salt: bytes, log_n: int) -> bytes:
    n = 1 << log_n
    return hashlib.scrypt(password, salt=SCRYPT_LABEL + salt, n=n, r=8, p=1,
                          maxmem=128 * 8 * n + 4 * 1024 * 1024, dklen=32)


def _wrap_lines(body: bytes) -> bytes:
    """Base64-Rumpf in 64er-Zeilen; die letzte Zeile ist kürzer (ggf. leer)."""
    enc = _b64(body)
    lines = [enc[i:i + 64] for i in range(0, len(enc), 64)]
    if not lines or len(lines[-1]) == 64:
        lines.append(b"")
    return b"\n".join(lines) + b"\n"


def _header(file_key: bytes, password: bytes, log_n: int) -> bytes:
    salt = os.urandom(16)
    wrap = ChaCha20Poly1305(_scrypt(password, salt, log_n)).encrypt(bytes(12), file_key, None)
    head = (VERSION_LINE + b"\n" + b"-> scrypt " + _b64(salt) + b" " + str(log_n).encode()
            + b"\n" + _wrap_lines(wrap) + b"---")
    mac = hmac.new(_hkdf(file_key, b"", b"header"), head, hashlib.sha256).digest()
    return head + b" " + _b64(mac) + b"\n"


def _nonce(counter: int, last: bool) -> bytes:
    return counter.to_bytes(11, "big") + (b"\x01" if last else b"\x00")


# --------------------------------------------------------------------------
# Verschlüsseln
# --------------------------------------------------------------------------

class EncryptingReader:
    """Liest Klartext aus src und liefert beim Lesen die age-Datei.
    hooks bekommen jeden gelesenen Klartextblock (z. B. für Hashes)."""

    def __init__(self, src: BinaryIO, password: str, *, log_n: int | None = None,
                 hooks: Iterable[Hook] = ()):
        log_n = log_n or LOG_N
        file_key = os.urandom(16)
        nonce = os.urandom(16)
        self._buf = bytearray(_header(file_key, _password_bytes(password), log_n) + nonce)
        self._aead = ChaCha20Poly1305(_hkdf(file_key, nonce, b"payload"))
        self._src = src
        self._hooks = list(hooks)
        self._counter = 0
        self._done = False
        self._pending = self._read_chunk()

    def _read_chunk(self) -> bytes:
        data = bytearray()
        while len(data) < CHUNK:
            block = self._src.read(CHUNK - len(data))
            if not block:
                break
            data += block
        if data:
            for h in self._hooks:
                h(bytes(data))
        return bytes(data)

    def _fill(self) -> None:
        cur = self._pending
        if len(cur) == CHUNK:
            nxt = self._read_chunk()
            last = not nxt
        else:
            nxt, last = b"", True
        self._buf += self._aead.encrypt(_nonce(self._counter, last), cur, None)
        self._counter += 1
        self._pending = nxt
        self._done = last

    def read(self, n: int = -1) -> bytes:
        while not self._done and (n < 0 or len(self._buf) < n):
            self._fill()
        if n < 0 or n >= len(self._buf):
            out = bytes(self._buf)
            self._buf.clear()
        else:
            out = bytes(self._buf[:n])
            del self._buf[:n]
        return out

    def close(self) -> None:
        close = getattr(self._src, "close", None)
        if close:
            close()


def encrypt_bytes(data: bytes, password: str, *, log_n: int | None = None) -> bytes:
    return EncryptingReader(io.BytesIO(data), password, log_n=log_n).read()


# --------------------------------------------------------------------------
# Entschlüsseln
# --------------------------------------------------------------------------

def _parse_header(head: bytes) -> tuple[bytes, int, bytes, bytes, bytes]:
    """-> (salt, log_n, wrapped_key, mac_input, mac)"""
    lines = head.split(b"\n")
    if not lines or lines[0] != VERSION_LINE:
        raise AgeError("keine age-Datei")
    if len(lines) < 4 or not lines[1].startswith(b"-> "):
        raise AgeError("age-Kopf defekt")
    args = lines[1][3:].split(b" ")
    if args[0] != b"scrypt":
        raise AgeError("nicht mit Kennwort verschlüsselt")
    if len(args) != 3 or not re.fullmatch(rb"[1-9][0-9]*", args[2]):
        raise AgeError("scrypt-Angaben ungültig")
    salt = _unb64(args[1], 16)
    log_n = int(args[2])
    body = []
    i = 2
    while True:
        if i >= len(lines):
            raise AgeError("age-Kopf defekt")
        line = lines[i]
        if line.startswith(b"-"):
            raise AgeError("age-Kopf defekt")
        body.append(line)
        i += 1
        if len(line) < 64:
            break
        if len(line) != 64:
            raise AgeError("age-Kopf defekt")
    if i != len(lines) - 1 or not lines[i].startswith(b"--- "):
        # weitere Empfänger: bei Kennwortdateien nicht erlaubt
        raise AgeError("age-Kopf: Kennwort muss einziger Empfänger sein")
    wrapped = _unb64(b"".join(body), 32)
    mac_input = b"\n".join(lines[:i]) + b"\n---"
    mac = _unb64(lines[i][4:], 32)
    return salt, log_n, wrapped, mac_input, mac


class DecryptingWriter:
    """Nimmt die age-Datei per write() entgegen und schreibt den Klartext nach
    dst. close() prüft den letzten Chunk – erst danach ist das Ergebnis gültig."""

    def __init__(self, dst: BinaryIO, password: str, *, hooks: Iterable[Hook] = (),
                 max_log_n: int = MAX_LOG_N):
        self._dst = dst
        self._password = _password_bytes(password)
        self._hooks = list(hooks)
        self._max_log_n = max_log_n
        self._buf = bytearray()
        self._aead: ChaCha20Poly1305 | None = None
        self._counter = 0
        self._closed = False

    def _start(self) -> bool:
        end = self._buf.find(b"\n--- ")
        if end < 0:
            if len(self._buf) > _MAX_HEADER:
                raise AgeError("age-Kopf zu lang")
            return False
        nl = self._buf.find(b"\n", end + 1)
        if nl < 0 or len(self._buf) < nl + 1 + 16:
            if len(self._buf) > _MAX_HEADER:
                raise AgeError("age-Kopf zu lang")
            return False
        salt, log_n, wrapped, mac_input, mac = _parse_header(bytes(self._buf[:nl]))
        if log_n > self._max_log_n:
            raise AgeError(f"scrypt-Aufwand zu hoch (2^{log_n})")
        try:
            file_key = ChaCha20Poly1305(_scrypt(self._password, salt, log_n)).decrypt(
                bytes(12), wrapped, None)
        except InvalidTag:
            raise WrongPassword() from None
        want = hmac.new(_hkdf(file_key, b"", b"header"), mac_input, hashlib.sha256).digest()
        if not hmac.compare_digest(want, mac):
            raise AgeError("age-Kopf beschädigt (MAC)")
        nonce = bytes(self._buf[nl + 1:nl + 17])
        self._aead = ChaCha20Poly1305(_hkdf(file_key, nonce, b"payload"))
        del self._buf[:nl + 17]
        return True

    def _chunk(self, data: bytes, last: bool) -> None:
        try:
            pt = self._aead.decrypt(_nonce(self._counter, last), data, None)
        except InvalidTag:
            raise AgeError("age-Daten beschädigt") from None
        if last and not pt and self._counter > 0:
            raise AgeError("age-Daten: leerer letzter Abschnitt")
        self._counter += 1
        if pt:
            for h in self._hooks:
                h(pt)
            self._dst.write(pt)

    def write(self, data: bytes) -> int:
        if self._closed:
            raise ValueError("geschlossen")
        self._buf += data
        if self._aead is None and not self._start():
            return len(data)
        # nur Chunks verarbeiten, hinter denen noch Daten stehen (nicht der letzte)
        while len(self._buf) > ENC_CHUNK:
            self._chunk(bytes(self._buf[:ENC_CHUNK]), last=False)
            del self._buf[:ENC_CHUNK]
        return len(data)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._aead is None and not self._start():
            raise AgeError("age-Datei unvollständig")
        if len(self._buf) < TAG:
            raise AgeError("age-Datei unvollständig")
        self._chunk(bytes(self._buf), last=True)
        self._buf.clear()


def decrypt_bytes(data: bytes, password: str, *, max_log_n: int = MAX_LOG_N) -> bytes:
    out = io.BytesIO()
    w = DecryptingWriter(out, password, max_log_n=max_log_n)
    w.write(data)
    w.close()
    return out.getvalue()


def is_age_password_file(head: bytes) -> bool:
    return head.startswith(VERSION_LINE + b"\n-> scrypt ")
