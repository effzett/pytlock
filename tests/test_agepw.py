"""age-Kennwortschicht: Rundreisen, Fehlerfälle, Formatdetails und – wenn das
Go-Prüfprogramm vorhanden ist (CI) – Gegenprobe mit der age-Referenzbibliothek."""
import io
import os
import re
import shutil
import subprocess

import pytest

from pytlock import agepw

LN = 10   # kleiner Aufwand, damit die Tests schnell sind


@pytest.mark.parametrize("size", [0, 1, agepw.CHUNK - 1, agepw.CHUNK, agepw.CHUNK + 1,
                                  3 * agepw.CHUNK, 3 * agepw.CHUNK + 17])
def test_roundtrip_sizes(size):
    data = os.urandom(size)
    ct = agepw.encrypt_bytes(data, "geheim", log_n=LN)
    assert agepw.decrypt_bytes(ct, "geheim") == data
    chunks = max(1, -(-size // agepw.CHUNK))
    head_end = ct.index(b"\n", ct.index(b"\n--- ")+1) + 1
    assert len(ct) == head_end + 16 + size + 16 * chunks


def test_header_format():
    ct = agepw.encrypt_bytes(b"x", "pw", log_n=LN)
    lines = ct.split(b"\n")
    assert lines[0] == b"age-encryption.org/v1"
    assert re.fullmatch(rb"-> scrypt [A-Za-z0-9+/]{22} 10", lines[1])
    assert re.fullmatch(rb"[A-Za-z0-9+/]{43}", lines[2])
    assert re.fullmatch(rb"--- [A-Za-z0-9+/]{43}", lines[3])
    assert agepw.is_age_password_file(ct)


def test_wrong_password():
    ct = agepw.encrypt_bytes(b"inhalt", "richtig", log_n=LN)
    with pytest.raises(agepw.WrongPassword):
        agepw.decrypt_bytes(ct, "falsch")


def test_unicode_nfc():
    ct = agepw.encrypt_bytes(b"x", "Grüße", log_n=LN)           # NFC
    assert agepw.decrypt_bytes(ct, "Grüße") == b"x"            # NFD


def test_streaming_small_writes_and_hooks():
    data = os.urandom(2 * agepw.CHUNK + 5)
    seen = []
    r = agepw.EncryptingReader(io.BytesIO(data), "pw", log_n=LN, hooks=[seen.append])
    ct = b""
    while block := r.read(1000):
        ct += block
    assert b"".join(seen) == data
    out, got = io.BytesIO(), []
    w = agepw.DecryptingWriter(out, "pw", hooks=[got.append])
    for i in range(0, len(ct), 777):
        w.write(ct[i:i + 777])
    w.close()
    assert out.getvalue() == data and b"".join(got) == data


@pytest.mark.parametrize("cut", ["truncate_chunk", "drop_last", "flip", "append"])
def test_tampering_detected(cut):
    data = os.urandom(agepw.CHUNK + 10)
    ct = bytearray(agepw.encrypt_bytes(data, "pw", log_n=LN))
    if cut == "truncate_chunk":
        ct = ct[:-5]
    elif cut == "drop_last":
        ct = ct[:-(10 + 16)]                 # nur noch ein voller Chunk ohne Endmarke
    elif cut == "flip":
        ct[-3] ^= 1
    else:
        ct += b"x" * 20
    with pytest.raises(agepw.AgeError) as ei:
        agepw.decrypt_bytes(bytes(ct), "pw")
    assert not isinstance(ei.value, agepw.WrongPassword)


def test_header_mac_and_work_factor():
    ct = agepw.encrypt_bytes(b"x", "pw", log_n=LN)
    i = ct.index(b"--- ") + 4
    bad = ct[:i] + (b"A" if ct[i:i + 1] != b"A" else b"B") + ct[i + 1:]
    with pytest.raises(agepw.AgeError):
        agepw.decrypt_bytes(bad, "pw")
    with pytest.raises(agepw.AgeError, match="Aufwand"):
        agepw.decrypt_bytes(ct, "pw", max_log_n=9)


def test_rejects_other_files():
    with pytest.raises(agepw.AgeError):
        agepw.decrypt_bytes(b"hallo welt\n" * 10, "pw")
    x25519 = (b"age-encryption.org/v1\n-> X25519 abc\n" + b"A" * 43 + b"\n--- " + b"A" * 43
              + b"\n" + bytes(40))
    with pytest.raises(agepw.AgeError, match="nicht mit Kennwort"):
        agepw.decrypt_bytes(x25519, "pw")
    with pytest.raises(ValueError):
        agepw.encrypt_bytes(b"x", "")


def _helper():
    exe = os.environ.get("PYTLOCK_AGEPW") or shutil.which("agepw-interop")
    if not exe:
        pytest.skip("Go-Prüfprogramm (age-Referenz) nicht vorhanden – läuft in der Release-CI")
    return exe


@pytest.mark.parametrize("size", [0, 5, agepw.CHUNK, 2 * agepw.CHUNK + 3])
def test_interop_with_age_reference(tmp_path, size):
    exe = _helper()
    data = os.urandom(size)
    pw = tmp_path / "pw"
    pw.write_text("Kennwort Jahrgang 2026 äöü", encoding="utf-8")
    # pytlock -> age
    ct = agepw.encrypt_bytes(data, pw.read_text(encoding="utf-8"), log_n=LN)
    r = subprocess.run([exe, "dec", str(pw)], input=ct, capture_output=True)
    assert r.returncode == 0, r.stderr
    assert r.stdout == data
    # age -> pytlock
    r = subprocess.run([exe, "enc", str(pw)], input=data, capture_output=True)
    assert r.returncode == 0, r.stderr
    assert agepw.decrypt_bytes(r.stdout, pw.read_text(encoding="utf-8")) == data
    # falsches Kennwort lehnt auch age ab
    pw.write_text("falsch", encoding="utf-8")
    assert subprocess.run([exe, "dec", str(pw)], input=ct, capture_output=True).returncode != 0
