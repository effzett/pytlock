"""Ordner verschlüsseln/entschlüsseln und plattformfestes Auspacken.

Die Namensregeln der Zielsysteme werden über target="windows"/"darwin"/
"linux" auf jedem Runner geprüft; die Roundtrip-Tests laufen zusätzlich
echt auf macOS, Windows und Linux (Release-Workflow und CI-Matrix).
"""
import io
import json
import os
import stat
import sys
import threading
import time
import unicodedata
import zipfile
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import FakeDrand
from pytlock import core
from pytlock import folder as F
from pytlock.drand import QUICKNET
from pytlock.tle import Cancelled

LATEST = 20_000_000
TARGET = QUICKNET.round_time(LATEST + 100) - timedelta(seconds=1)


def _mk(p: Path, data: bytes = b"") -> Path:
    os.makedirs(F._fs(p.parent), exist_ok=True)
    with open(F._fs(p), "wb") as fh:
        fh.write(data)
    return p


def _tree(root: Path) -> dict[str, bytes | None]:
    """Relativer Pfad (NFC, "/") -> Inhalt; Ordner -> None."""
    out = {}
    base = F._fs(root)
    for dp, dns, fns in os.walk(base):
        rel = dp[len(base):].strip(os.sep).replace(os.sep, "/")
        for d in dns:
            out[unicodedata.normalize("NFC", f"{rel}/{d}".strip("/"))] = None
        for f in fns:
            with open(os.path.join(dp, f), "rb") as fh:
                out[unicodedata.normalize("NFC", f"{rel}/{f}".strip("/"))] = fh.read()
    return out


def _encrypt_dir(src: Path, dst: Path, fake_tle, tsa, **kw):
    return core.encrypt_file(src, dst, TARGET, drand=FakeDrand(LATEST), tle=fake_tle,
                             post=tsa.post, anchors=tsa.anchors, **kw)


def _decrypt(dst: Path, out: Path, fake_tle, tsa, **kw):
    fake_tle.set_latest(LATEST + 100)
    return core.decrypt_file(dst, out, drand=FakeDrand(LATEST + 100), tle=fake_tle,
                             anchors=tsa.anchors, **kw)


def _sample(root: Path) -> Path:
    _mk(root / "brief.txt", b"Hallo\n")
    _mk(root / "leer.bin")
    _mk(root / "Unterordner" / "tief" / "daten.bin", os.urandom(70_000))
    # macOS liefert Namen oft in NFD; im Archiv landen sie als NFC
    _mk(root / unicodedata.normalize("NFD", "Lösung Aufgabe 3.pdf"), b"%PDF-1.7\n")
    _mk(root / "Größen & Maße (v2).txt", "äöü€".encode())
    os.makedirs(root / "leerer Ordner")
    return root


# --------------------------------------------------------------------------
# Roundtrip über core (echt auf jeder Plattform)
# --------------------------------------------------------------------------

def test_folder_roundtrip(tmp_path, fake_tle, tsa):
    src = _sample(tmp_path / "Aufgaben")
    dst = tmp_path / "out.pytlock"
    res = _encrypt_dir(src, dst, fake_tle, tsa)
    assert res.kind == F.KIND_FOLDER
    assert res.plan.files == 5 and res.plan.dirs == 3
    out = tmp_path / "ziel"
    out.mkdir()
    r = _decrypt(dst, out, fake_tle, tsa)
    assert r.kind == F.KIND_FOLDER
    assert r.output == out / "Aufgaben"
    assert _tree(r.output) == _tree(src)
    assert r.extracted.files == 5
    assert r.extracted.renamed == []
    # keine Reste
    assert sorted(p.name for p in out.iterdir()) == ["Aufgaben"]


def test_names_not_exposed_in_metadata(tmp_path, fake_tle, tsa):
    src = _sample(tmp_path / "Geheimprojekt")
    dst = tmp_path / "out.pytlock"
    _encrypt_dir(src, dst, fake_tle, tsa)
    with zipfile.ZipFile(dst) as zf:
        for n in (core.META, core.README):
            text = zf.read(n).decode()
            assert "Geheimprojekt" not in text and "brief.txt" not in text


def test_payload_is_plain_zip_for_tle_and_old_versions(tmp_path, fake_tle, tsa):
    """Ohne pytlock (tle -d) bzw. mit älterem pytlock kommt ein normales ZIP
    mit dem Ordner als oberster Ebene heraus."""
    src = _sample(tmp_path / "Aufgaben")
    dst = tmp_path / "out.pytlock"
    _encrypt_dir(src, dst, fake_tle, tsa)
    fake_tle.set_latest(LATEST + 100)
    with zipfile.ZipFile(dst) as zf:
        plain = fake_tle.decrypt_bytes(zf.read(core.PAYLOAD))
        secret = json.loads(fake_tle.decrypt_bytes(zf.read(core.SECRET)))
    assert secret["filename"] == "Aufgaben.zip"
    assert secret["kind"] == "folder"
    assert secret["size"] == len(plain)
    with zipfile.ZipFile(io.BytesIO(plain)) as z:
        assert z.testzip() is None
        names = z.namelist()
        assert all(n.startswith("Aufgaben/") for n in names)
        assert "Aufgaben/Lösung Aufgabe 3.pdf" in names          # NFC
        assert all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist())
        info = z.getinfo("Aufgaben/Lösung Aufgabe 3.pdf")
        assert info.flag_bits & 0x800                              # UTF-8-Flag


def test_existing_folder_not_overwritten(tmp_path, fake_tle, tsa):
    src = _sample(tmp_path / "Aufgaben")
    dst = tmp_path / "out.pytlock"
    _encrypt_dir(src, dst, fake_tle, tsa)
    out = tmp_path / "ziel"
    _mk(out / "Aufgaben" / "brief.txt", b"alt")
    r = _decrypt(dst, out, fake_tle, tsa)
    assert r.output.name == "Aufgaben (2)"
    assert (out / "Aufgaben" / "brief.txt").read_bytes() == b"alt"


def test_empty_folder(tmp_path, fake_tle, tsa):
    src = tmp_path / "Leer"
    src.mkdir()
    dst = tmp_path / "out.pytlock"
    _encrypt_dir(src, dst, fake_tle, tsa)
    out = tmp_path / "ziel"
    out.mkdir()
    r = _decrypt(dst, out, fake_tle, tsa)
    assert r.output.is_dir() and list(r.output.iterdir()) == []


def test_output_inside_source_is_excluded(tmp_path, fake_tle, tsa):
    src = _sample(tmp_path / "Aufgaben")
    dst = src / "selbst.pytlock"
    _encrypt_dir(src, dst, fake_tle, tsa)
    out = tmp_path / "ziel"
    out.mkdir()
    r = _decrypt(dst, out, fake_tle, tsa)
    assert "selbst.pytlock" not in _tree(r.output)


def test_long_paths(tmp_path, fake_tle, tsa):
    """Pfade über 260 Zeichen (unter Windows nur mit \\\\?\\-Präfix möglich)."""
    src = tmp_path / "Lang"
    deep = src
    for i in range(6):
        deep = deep / (f"{i}_" + "x" * 48)
    _mk(deep / "datei.txt", b"tief")
    assert len(str(deep / "datei.txt")) > 300
    dst = tmp_path / "out.pytlock"
    _encrypt_dir(src, dst, fake_tle, tsa)
    out = tmp_path / "ziel"
    out.mkdir()
    r = _decrypt(dst, out, fake_tle, tsa)
    assert _tree(r.output) == _tree(src)


def test_mtime_preserved(tmp_path, fake_tle, tsa):
    src = tmp_path / "Zeit"
    f = _mk(src / "a.txt", b"x")
    old = 1_600_000_000  # 2020-09-13, UTC – unabhängig von der Zeitzone
    os.utime(f, (old, old))
    dst = tmp_path / "out.pytlock"
    _encrypt_dir(src, dst, fake_tle, tsa)
    out = tmp_path / "ziel"
    out.mkdir()
    r = _decrypt(dst, out, fake_tle, tsa)
    assert int((r.output / "a.txt").stat().st_mtime) == old


@pytest.mark.skipif(os.name == "nt", reason="Ausführbar-Bit gibt es unter Windows nicht")
def test_executable_bit_preserved(tmp_path, fake_tle, tsa):
    src = tmp_path / "Skripte"
    f = _mk(src / "run.sh", b"#!/bin/sh\n")
    os.chmod(f, 0o755)
    _mk(src / "plain.txt", b"x")
    dst = tmp_path / "out.pytlock"
    _encrypt_dir(src, dst, fake_tle, tsa)
    out = tmp_path / "ziel"
    out.mkdir()
    r = _decrypt(dst, out, fake_tle, tsa)
    assert (r.output / "run.sh").stat().st_mode & stat.S_IXUSR
    assert not (r.output / "plain.txt").stat().st_mode & stat.S_IXUSR


def test_cancel_during_folder_encryption(tmp_path, fake_tle, tsa):
    src = tmp_path / "Gross"
    for i in range(8):
        _mk(src / f"f{i}.bin", os.urandom(1024 * 1024))
    dst = tmp_path / "out.pytlock"
    cancel = threading.Event()

    def progress(phase, done, total):
        if phase == "encrypt" and done > 2 * 1024 * 1024:
            cancel.set()

    with pytest.raises(Cancelled):
        _encrypt_dir(src, dst, fake_tle, tsa, progress=progress, cancel=cancel)
    assert not dst.exists()
    assert not list(tmp_path.glob("*.part"))


def test_unreadable_file_aborts(tmp_path, fake_tle, tsa, monkeypatch):
    src = _sample(tmp_path / "Aufgaben")
    real_open = open

    def bad_open(p, *a, **k):
        if str(p).endswith("daten.bin"):
            raise PermissionError(13, "Permission denied", str(p))
        return real_open(p, *a, **k)

    monkeypatch.setattr("builtins.open", bad_open)
    dst = tmp_path / "out.pytlock"
    with pytest.raises(core.PytlockError, match="daten.bin"):
        _encrypt_dir(src, dst, fake_tle, tsa)
    monkeypatch.undo()
    assert not dst.exists()


def test_extract_failure_keeps_archive(tmp_path, fake_tle, tsa, monkeypatch):
    src = _sample(tmp_path / "Aufgaben")
    dst = tmp_path / "out.pytlock"
    _encrypt_dir(src, dst, fake_tle, tsa)

    def boom(*a, **k):
        raise F.FolderError("Platte voll")

    monkeypatch.setattr(F, "extract", boom)
    out = tmp_path / "ziel"
    out.mkdir()
    with pytest.raises(core.PytlockError, match="aufbewahrt"):
        _decrypt(dst, out, fake_tle, tsa)
    kept = out / "Aufgaben.zip"
    assert kept.is_file()
    with zipfile.ZipFile(kept) as z:
        assert z.testzip() is None
    assert not list(out.glob(".pytlock-*"))


def test_self_decrypting_folder(tmp_path, fake_tle, tsa):
    src = _sample(tmp_path / "Aufgaben")
    dst = tmp_path / "out.tlock.html"
    _encrypt_dir(src, dst, fake_tle, tsa, self_decrypting=True)
    out = tmp_path / "ziel"
    out.mkdir()
    r = _decrypt(dst, out, fake_tle, tsa)
    assert _tree(r.output) == _tree(src)


def test_self_decrypting_folder_size_limit(tmp_path, fake_tle, tsa, monkeypatch):
    from pytlock import sfx
    monkeypatch.setattr(sfx, "MAX_SOURCE_SIZE", 1000)
    src = tmp_path / "Gross"
    _mk(src / "a.bin", b"x" * 2000)
    with pytest.raises(core.PytlockError):
        _encrypt_dir(src, tmp_path / "out.tlock.html", fake_tle, tsa, self_decrypting=True)


# --------------------------------------------------------------------------
# Packen
# --------------------------------------------------------------------------

def test_scan_ignores_system_junk(tmp_path):
    root = tmp_path / "R"
    _mk(root / ".DS_Store")
    _mk(root / "Thumbs.db")
    _mk(root / "desktop.ini")
    _mk(root / "._brief.txt")
    _mk(root / "__MACOSX" / "x")
    _mk(root / "brief.txt", b"x")
    _mk(root / ".gitignore", b"x")   # normale versteckte Datei bleibt
    plan = F.scan(root)
    names = [e.arcname for e in plan.entries]
    assert names == ["R/", "R/.gitignore", "R/brief.txt"]
    assert len(plan.ignored) == 5


@pytest.mark.skipif(os.name == "nt", reason="Symlinks brauchen unter Windows Sonderrechte")
def test_scan_skips_symlinks(tmp_path):
    root = tmp_path / "R"
    _mk(root / "a.txt", b"x")
    outside = _mk(tmp_path / "geheim.txt", b"nicht mitnehmen")
    os.symlink(outside, root / "link.txt")
    os.symlink(tmp_path, root / "linkdir")
    plan = F.scan(root)
    assert [e.arcname for e in plan.entries] == ["R/", "R/a.txt"]
    assert len(plan.skipped) == 2


@pytest.mark.skipif(os.name == "nt" or sys.platform == "darwin",
                    reason="nur auf Dateisystemen, die solche Namen erlauben")
def test_scan_warns_about_unportable_names(tmp_path):
    root = tmp_path / "R"
    for n in ("a:b.txt", "CON.txt", "punkt.", "A.txt", "a.txt"):
        _mk(root / n, b"x")
    plan = F.scan(root)
    text = "\n".join(plan.warnings)
    assert "a:b.txt" in text and "CON.txt" in text and "punkt." in text
    assert "Groß-/Kleinschreibung" in text


# --------------------------------------------------------------------------
# Namensregeln
# --------------------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    ("brief.txt", "brief.txt"),
    ("a:b.txt", "a_b.txt"),
    ('wer?wie*was<>|"', "wer_wie_was____"),
    ("back\\slash", "back_slash"),
    ("CON", "_CON"),
    ("con.txt", "_con.txt"),
    ("Aux.tar.gz", "_Aux.tar.gz"),
    ("COM1", "_COM1"),
    ("LPT9.log", "_LPT9.log"),
    ("CONSOLE.txt", "CONSOLE.txt"),
    ("ende.", "ende_"),
    ("ende ", "ende_"),
    ("...", "_"),
    ("tab\there", "tab_here"),
    ("", "_"),
])
def test_sanitize_windows(raw, expected):
    assert F.sanitize_component(raw, "windows") == expected


@pytest.mark.parametrize("target", ["darwin", "linux"])
def test_sanitize_posix_keeps_windows_specials(target):
    assert F.sanitize_component("a:b?.txt", target) == "a:b?.txt"
    assert F.sanitize_component("CON", target) == "CON"
    assert F.sanitize_component("ende.", target) == "ende."
    assert F.sanitize_component("zeile\nneu", target) == "zeile_neu"


def test_sanitize_normalizes_to_nfc():
    nfd = unicodedata.normalize("NFD", "Lösung")
    assert F.sanitize_component(nfd, "linux") == "Lösung"


@pytest.mark.parametrize("target", ["windows", "darwin", "linux"])
def test_sanitize_truncates_long_names(target):
    out = F.sanitize_component("ä" * 300 + ".pdf", target)
    assert out.endswith(".pdf")
    if target == "windows":
        assert len(out) <= 255
    else:
        assert len(out.encode()) <= 255


# --------------------------------------------------------------------------
# Auspacken fremder/manipulierter Archive (wie von einem anderen System)
# --------------------------------------------------------------------------

def _zip(tmp_path: Path, entries: list[tuple[str, bytes | None]], unix_modes=None) -> Path:
    p = tmp_path / "in.zip"
    with zipfile.ZipFile(p, "w") as z:
        for name, data in entries:
            zi = zipfile.ZipInfo(name)
            if unix_modes and name in unix_modes:
                zi.create_system = 3
                zi.external_attr = unix_modes[name] << 16
            z.writestr(zi, data if data is not None else b"")
    return p


def _all_inside(root: Path, out: Path) -> bool:
    base = os.path.realpath(out)
    return all(os.path.realpath(p).startswith(base) for p in root.rglob("*"))


def test_extract_linux_names_on_windows(tmp_path):
    z = _zip(tmp_path, [
        ("Top/", None),
        ("Top/a:b.txt", b"1"),
        ("Top/CON.txt", b"2"),
        ("Top/ende.", b"3"),
        ("Top/ordner:x/datei?.txt", b"4"),
    ])
    out = tmp_path / "o"
    out.mkdir()
    r = F.extract(z, out, "Top", target="windows")
    t = _tree(r.path)
    assert t["a_b.txt"] == b"1"
    assert t["_CON.txt"] == b"2"
    assert t["ende_"] == b"3"
    assert t["ordner_x/datei_.txt"] == b"4"
    assert len(r.renamed) == 5          # vier Dateien und der Ordner "ordner:x"
    assert "a:b.txt → a_b.txt" in r.renamed
    assert "ordner:x/datei?.txt → ordner_x/datei_.txt" in r.renamed


@pytest.mark.parametrize("target", ["windows", "darwin"])
def test_extract_case_collision_on_case_insensitive(tmp_path, target):
    z = _zip(tmp_path, [("Top/A.txt", b"gross"), ("Top/a.txt", b"klein"),
                        ("Top/Dir/x", b"1"), ("Top/dir/y", b"2")])
    out = tmp_path / "o"
    out.mkdir()
    r = F.extract(z, out, "Top", target=target)
    t = _tree(r.path)
    contents = sorted(v for v in t.values() if v is not None)
    assert contents == [b"1", b"2", b"gross", b"klein"]   # nichts verloren
    assert r.files == 4
    assert len(r.renamed) == 2


def test_extract_nfc_nfd_collision(tmp_path):
    nfc = unicodedata.normalize("NFC", "Lösung.txt")
    nfd = unicodedata.normalize("NFD", "Lösung.txt")
    z = _zip(tmp_path, [(f"Top/{nfc}", b"1"), (f"Top/{nfd}", b"2")])
    for target in ("windows", "darwin", "linux"):
        out = tmp_path / f"o-{target}"
        out.mkdir()
        r = F.extract(z, out, "Top", target=target)
        assert sorted(v for v in _tree(r.path).values()) == [b"1", b"2"]
        assert all(unicodedata.is_normalized("NFC", n) for n in _tree(r.path))


@pytest.mark.parametrize("target", ["windows", "darwin", "linux"])
def test_extract_rejects_path_traversal(tmp_path, target):
    z = _zip(tmp_path, [
        ("Top/ok.txt", b"ok"),
        ("Top/../../boese.txt", b"x"),
        ("../boese2.txt", b"x"),
        ("/etc/boese3.txt", b"x"),
        ("Top/..\\..\\boese4.txt", b"x"),
        ("C:/boese5.txt", b"x"),
    ])
    out = tmp_path / "o"
    out.mkdir()
    r = F.extract(z, out, "Top", target=target)
    assert _all_inside(r.path, out)
    assert not list(tmp_path.glob("boese*"))
    assert not list(out.glob("boese*"))
    # Die beiden ".."-Einträge. Unter Windows wandelt zipfile "\\" in Namen in
    # "/" um, dann ist auch "..\\..\\boese4.txt" ein Ausbruchsversuch.
    assert len(r.skipped) == (3 if os.name == "nt" else 2)
    # keine gemeinsame oberste Ebene -> "Top" bleibt Unterordner
    assert (r.path / "Top" / "ok.txt").read_bytes() == b"ok"


def test_extract_skips_symlink_entries(tmp_path):
    z = _zip(tmp_path, [("Top/link", b"/etc/passwd"), ("Top/a.txt", b"a")],
             unix_modes={"Top/link": stat.S_IFLNK | 0o777})
    out = tmp_path / "o"
    out.mkdir()
    r = F.extract(z, out, "Top")
    assert not os.path.lexists(r.path / "link")
    assert r.skipped and "Symlink" in r.skipped[0]


@pytest.mark.filterwarnings("ignore:Duplicate name")
def test_extract_duplicate_entries_keep_both(tmp_path):
    z = _zip(tmp_path, [("Top/a.txt", b"1"), ("Top/a.txt", b"2")])
    out = tmp_path / "o"
    out.mkdir()
    r = F.extract(z, out, "Top")
    assert sorted(_tree(r.path).values()) == [b"1", b"2"]


def test_extract_file_and_dir_same_name(tmp_path):
    z = _zip(tmp_path, [("Top/x", b"datei"), ("Top/x/y.txt", b"inhalt")])
    out = tmp_path / "o"
    out.mkdir()
    r = F.extract(z, out, "Top")
    t = _tree(r.path)
    assert t["x"] == b"datei"
    assert t["x (2)/y.txt"] == b"inhalt"


def test_extract_without_common_top_folder(tmp_path):
    z = _zip(tmp_path, [("a.txt", b"1"), ("b/c.txt", b"2")])
    out = tmp_path / "o"
    out.mkdir()
    r = F.extract(z, out, "Paket")
    assert r.path.name == "Paket"
    assert _tree(r.path) == {"a.txt": b"1", "b": None, "b/c.txt": b"2"}


def test_extract_unsafe_top_name(tmp_path):
    z = _zip(tmp_path, [("x/a.txt", b"1")])
    out = tmp_path / "o"
    out.mkdir()
    r = F.extract(z, out, "../../oben", target="windows")
    assert r.path.parent == out
    assert _all_inside(r.path, out)


def test_extract_cancel_leaves_nothing(tmp_path):
    z = _zip(tmp_path, [(f"Top/f{i}", b"x" * 100_000) for i in range(5)])
    out = tmp_path / "o"
    out.mkdir()
    cancel = threading.Event()

    def progress(done, total):
        cancel.set()

    with pytest.raises(Cancelled):
        F.extract(z, out, "Top", progress=progress, cancel=cancel)
    assert list(out.iterdir()) == []


def test_extract_disk_space_check(tmp_path, monkeypatch):
    z = _zip(tmp_path, [("Top/a", b"x" * 1000)])
    out = tmp_path / "o"
    out.mkdir()
    from collections import namedtuple
    U = namedtuple("U", "total used free")
    monkeypatch.setattr(F.shutil, "disk_usage", lambda p: U(10, 10, 10))
    with pytest.raises(F.FolderError, match="Speicherplatz"):
        F.extract(z, out, "Top")
    assert list(out.iterdir()) == []


# --------------------------------------------------------------------------
# Datenstrom
# --------------------------------------------------------------------------

def test_zipstream_equals_direct_write(tmp_path):
    root = _sample(tmp_path / "R")
    plan = F.scan(root)
    buf = io.BytesIO()
    F.write_zip(plan, buf)
    with F.ZipStream(plan) as zs:
        streamed = b""
        while block := zs.read(7777):
            streamed += block
    with zipfile.ZipFile(io.BytesIO(streamed)) as a, zipfile.ZipFile(buf) as b:
        assert a.namelist() == b.namelist()
        for n in a.namelist():
            assert a.read(n) == b.read(n)
    assert len(streamed) <= plan.estimated_zip_size


def test_zipstream_error_propagates(tmp_path):
    root = tmp_path / "R"
    f = _mk(root / "a.txt", b"x")
    plan = F.scan(root)
    os.remove(f)
    with F.ZipStream(plan) as zs, pytest.raises(F.FolderError):
        while zs.read(1024):
            pass


def test_zipstream_close_while_producer_blocked(tmp_path):
    root = tmp_path / "R"
    for i in range(20):
        _mk(root / f"{i}.bin", b"x" * (1024 * 1024))
    zs = F.ZipStream(F.scan(root))
    zs.read(10)
    t0 = time.monotonic()
    zs.close()
    assert time.monotonic() - t0 < 3
    assert not zs._t.is_alive()


# --------------------------------------------------------------------------
# Texte
# --------------------------------------------------------------------------

def test_result_texts(tmp_path, fake_tle, tsa):
    from pytlock import strings as S
    from pytlock.cli import decrypt_text, encrypt_details
    src = _sample(tmp_path / "Aufgaben")
    _mk(src / ".DS_Store")
    dst = tmp_path / "out.pytlock"
    res = _encrypt_dir(src, dst, fake_tle, tsa)
    t = encrypt_details(res)
    assert "Ordner „Aufgaben“ mit 5 Dateien in 3 Unterordnern" in t
    assert "Systemdateien weggelassen" in t and ": 1" in t
    out = tmp_path / "o"
    out.mkdir()
    r = _decrypt(dst, out, fake_tle, tsa)
    assert "5 Dateien in 3 Unterordnern" in decrypt_text(r)
    assert "Umbenannt" not in decrypt_text(r)
    items = S.fmt_items([str(i) for i in range(20)], limit=15)
    assert items.count("\n") == 15 and "5 weitere" in items
