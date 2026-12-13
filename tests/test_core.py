import hashlib
import json
import os
import threading
import zipfile
from datetime import timedelta

import pytest

from conftest import FakeDrand
from pytlock import core
from pytlock.drand import QUICKNET
from pytlock.tle import Cancelled

LATEST = 20_000_000


def _target(rounds_ahead: int = 100):
    return QUICKNET.round_time(LATEST + rounds_ahead) - timedelta(seconds=1)


def _encrypt(tmp_path, fake_tle, tsa, data=b"geheim\n", name="brief.txt", **kw):
    src = tmp_path / name
    src.write_bytes(data)
    dst = tmp_path / "out.pytlock"
    res = core.encrypt_file(src, dst, _target(), drand=FakeDrand(LATEST), tle=fake_tle,
                            post=tsa.post, anchors=tsa.anchors, **kw)
    return src, dst, res


def test_roundtrip(tmp_path, fake_tle, tsa):
    src, dst, res = _encrypt(tmp_path, fake_tle, tsa)
    assert res.round == LATEST + 100
    out = tmp_path / "out"
    out.mkdir()
    fake_tle.set_latest(LATEST + 100)
    r = core.decrypt_file(dst, out, drand=FakeDrand(LATEST + 100), tle=fake_tle,
                          anchors=tsa.anchors)
    assert r.output.read_bytes() == src.read_bytes()
    assert r.original_name == "brief.txt"
    assert not list(out.glob("*.part"))


def test_container_layout_and_metadata(tmp_path, fake_tle, tsa):
    src, dst, res = _encrypt(tmp_path, fake_tle, tsa)
    with zipfile.ZipFile(dst) as zf:
        names = set(zf.namelist())
        meta = json.loads(zf.read(core.META))
        assert all(i.compress_type == zipfile.ZIP_STORED for i in zf.infolist())
    assert names == {core.META, core.PAYLOAD, core.SECRET, core.PAYLOAD_TSR,
                     core.COMMIT_TSR, core.README}
    assert meta["version"] == 1
    assert meta["drand"]["round"] == res.round
    assert meta["drand"]["chain_hash"] == QUICKNET.chain_hash
    assert {t["covers"] for t in meta["timestamps"]} == {"payload", "commitment"}


def test_plaintext_hash_not_exposed(tmp_path, fake_tle, tsa):
    """Erratbare Inhalte dürfen nicht über einen offenen Klartext-Hash prüfbar sein."""
    data = b"ja"
    _, dst, _ = _encrypt(tmp_path, fake_tle, tsa, data=data, name="antwort.txt")
    plain_hash = hashlib.sha256(data).hexdigest()
    with zipfile.ZipFile(dst) as zf:
        for n in (core.META, core.README):
            text = zf.read(n).decode()
            assert plain_hash not in text
            assert "antwort.txt" not in text


def test_too_early(tmp_path, fake_tle, tsa):
    _, dst, res = _encrypt(tmp_path, fake_tle, tsa)
    with pytest.raises(core.NotYet) as ei:
        core.decrypt_file(dst, tmp_path, drand=FakeDrand(LATEST + 10), tle=fake_tle,
                          anchors=tsa.anchors)
    assert ei.value.remaining_seconds == 90 * 3
    assert ei.value.target_round == res.round


def test_too_early_even_if_relay_lies_tle_refuses(tmp_path, fake_tle, tsa):
    """Auch wenn die Vorprüfung getäuscht wird, liefert tle vorher nichts."""
    _, dst, res = _encrypt(tmp_path, fake_tle, tsa)
    fake_tle.set_latest(LATEST)  # "echtes" Netz ist noch nicht so weit
    with pytest.raises(core.NotYet):
        core.decrypt_file(dst, tmp_path, drand=_LyingThenHonest(res.round, LATEST),
                          tle=fake_tle, anchors=tsa.anchors)


class _LyingThenHonest(FakeDrand):
    def __init__(self, lie, truth):
        super().__init__(truth)
        self.calls = 0
        self.lie = lie

    def latest_round(self):
        self.calls += 1
        return self.lie if self.calls == 1 else self.latest


def test_target_in_past_rejected(tmp_path, fake_tle, tsa):
    src = tmp_path / "a.txt"
    src.write_bytes(b"x")
    with pytest.raises(core.TargetInPast):
        core.encrypt_file(src, tmp_path / "o.pytlock", QUICKNET.round_time(LATEST - 5),
                          drand=FakeDrand(LATEST), tle=fake_tle, post=tsa.post,
                          anchors=tsa.anchors)
    assert not list(tmp_path.glob("*.pytlock*"))


def test_tampered_payload_detected(tmp_path, fake_tle, tsa):
    _, dst, res = _encrypt(tmp_path, fake_tle, tsa, data=b"A" * 5000)
    tampered = tmp_path / "t.pytlock"
    with zipfile.ZipFile(dst) as zin, zipfile.ZipFile(tampered, "w") as zout:
        for n in zin.namelist():
            b = zin.read(n)
            if n == core.PAYLOAD:
                b = b[:-1] + bytes([b[-1] ^ 1])
            zout.writestr(n, b)
    info = core.inspect(tampered, anchors=tsa.anchors)
    assert info.payload_hash_ok is False
    out = tmp_path / "o"
    out.mkdir()
    fake_tle.set_latest(res.round)
    with pytest.raises(core.IntegrityError):
        core.decrypt_file(tampered, out, drand=FakeDrand(res.round), tle=fake_tle,
                          anchors=tsa.anchors)
    assert list(out.iterdir()) == []


def test_inspect_reports_submission_time(tmp_path, fake_tle, tsa):
    _, dst, _ = _encrypt(tmp_path, fake_tle, tsa)
    info = core.inspect(dst, anchors=tsa.anchors)
    assert info.payload_hash_ok is True
    assert len(info.stamps) == 2 and not info.stamp_errors
    assert all(s.info.chain_verified for s in info.stamps)
    assert info.submission_time is not None


def test_cancel_removes_partial(tmp_path, fake_tle, tsa):
    src = tmp_path / "big.bin"
    src.write_bytes(os.urandom(3 * 1024 * 1024))
    ev = threading.Event()

    def progress(phase, done, total):
        if phase == "encrypt" and done >= 1024 * 1024:
            ev.set()

    with pytest.raises(Cancelled):
        core.encrypt_file(src, tmp_path / "o.pytlock", _target(), drand=FakeDrand(LATEST),
                          tle=fake_tle, post=tsa.post, anchors=tsa.anchors,
                          progress=progress, cancel=ev)
    assert not list(tmp_path.glob("o.pytlock*"))


def test_large_file_streaming(tmp_path, fake_tle, tsa):
    data = os.urandom(12 * 1024 * 1024 + 17)
    _, dst, res = _encrypt(tmp_path, fake_tle, tsa, data=data, name="gross.bin")
    out = tmp_path / "o"
    out.mkdir()
    fake_tle.set_latest(res.round)
    r = core.decrypt_file(dst, out, drand=FakeDrand(res.round), tle=fake_tle,
                          anchors=tsa.anchors)
    assert r.size == len(data)
    assert hashlib.sha256(r.output.read_bytes()).digest() == hashlib.sha256(data).digest()


def test_no_overwrite_on_decrypt(tmp_path, fake_tle, tsa):
    _, dst, res = _encrypt(tmp_path, fake_tle, tsa)
    out = tmp_path / "o"
    out.mkdir()
    (out / "brief.txt").write_text("schon da")
    fake_tle.set_latest(res.round)
    r = core.decrypt_file(dst, out, drand=FakeDrand(res.round), tle=fake_tle,
                          anchors=tsa.anchors)
    assert r.output.name == "brief (1).txt"
    assert (out / "brief.txt").read_text() == "schon da"


@pytest.mark.parametrize("raw,expected", [
    ("../../etc/passwd", "passwd"),
    ("C:\\Windows\\x.dll", "x.dll"),
    ("", "entschluesselt.bin"),
    ("a:b?.txt", "a_b_.txt"),
])
def test_safe_filename(raw, expected):
    assert core.safe_filename(raw) == expected


def test_rejects_non_container(tmp_path):
    p = tmp_path / "x.pytlock"
    p.write_bytes(b"kein zip")
    with pytest.raises(core.FormatError):
        core.inspect(p)


def test_output_must_not_be_source(tmp_path, fake_tle, tsa):
    src = tmp_path / "brief.txt"
    src.write_bytes(b"original")
    with pytest.raises(core.PytlockError, match="Original"):
        core.encrypt_file(src, src, _target(), drand=FakeDrand(LATEST), tle=fake_tle,
                          post=tsa.post, anchors=tsa.anchors)
    assert src.read_bytes() == b"original"


def test_output_must_not_be_folder(tmp_path, fake_tle, tsa):
    src = tmp_path / "brief.txt"
    src.write_bytes(b"x")
    with pytest.raises(core.PytlockError, match="Ordner"):
        core.encrypt_file(src, tmp_path, _target(), drand=FakeDrand(LATEST), tle=fake_tle,
                          post=tsa.post, anchors=tsa.anchors)


def test_existing_output_is_not_overwritten(tmp_path, fake_tle, tsa):
    """Zwei Dateien mit gleichem Zeitpunkt: der zweite Lauf darf den ersten
    Container nicht still überschreiben."""
    a = tmp_path / "a.txt"
    a.write_bytes(b"A")
    b = tmp_path / "b.txt"
    b.write_bytes(b"B")
    dst = tmp_path / "gleich.pytlock"
    kw = dict(drand=FakeDrand(LATEST), tle=fake_tle, post=tsa.post, anchors=tsa.anchors)
    core.encrypt_file(a, dst, _target(), **kw)
    first = dst.read_bytes()
    with pytest.raises(core.OutputExists):
        core.encrypt_file(b, dst, _target(), **kw)
    assert dst.read_bytes() == first
    core.encrypt_file(b, dst, _target(), overwrite=True, **kw)
    assert dst.read_bytes() != first


def test_output_is_source_refused_even_with_overwrite(tmp_path, fake_tle, tsa):
    src = tmp_path / "brief.txt"
    src.write_bytes(b"original")
    with pytest.raises(core.PytlockError, match="Original"):
        core.encrypt_file(src, src, _target(), drand=FakeDrand(LATEST), tle=fake_tle,
                          post=tsa.post, anchors=tsa.anchors, overwrite=True)
    assert src.read_bytes() == b"original"


def test_unique_path_keeps_double_suffix(tmp_path):
    p = tmp_path / "x.tlock.html"
    p.write_text("")
    assert core.unique_path(p).name == "x (1).tlock.html"
    q = tmp_path / "y.pytlock"
    q.write_text("")
    assert core.unique_path(q).name == "y (1).pytlock"


def test_html_copy_same_container(tmp_path, fake_tle, tsa):
    from pytlock import sfx
    src = tmp_path / "a.txt"
    src.write_bytes(b"inhalt")
    dst = tmp_path / "a.pytlock"
    html = core.html_sibling(dst)
    assert html.name == "a.tlock.html"
    res = core.encrypt_file(src, dst, _target(), drand=FakeDrand(LATEST), tle=fake_tle,
                            post=tsa.post, anchors=tsa.anchors, html_copy=html)
    assert res.outputs == [dst, html] and sfx.is_sfx(html)
    import io
    buf = io.BytesIO()
    sfx.extract(html, buf)
    assert buf.getvalue() == dst.read_bytes()


def test_html_copy_all_or_nothing(tmp_path, fake_tle, tsa, monkeypatch):
    from pytlock import sfx
    src = tmp_path / "a.txt"
    src.write_bytes(b"x")
    dst = tmp_path / "a.pytlock"

    def broken(*a, **k):
        raise OSError("Platte voll")
    monkeypatch.setattr(sfx, "wrap", broken)
    with pytest.raises(OSError):
        core.encrypt_file(src, dst, _target(), drand=FakeDrand(LATEST), tle=fake_tle,
                          post=tsa.post, anchors=tsa.anchors, html_copy=core.html_sibling(dst))
    assert not dst.exists() and not list(tmp_path.glob("*.part"))


def test_html_copy_existing_refused(tmp_path, fake_tle, tsa):
    src = tmp_path / "a.txt"
    src.write_bytes(b"x")
    dst = tmp_path / "a.pytlock"
    html = core.html_sibling(dst)
    html.write_text("alt")
    with pytest.raises(core.OutputExists):
        core.encrypt_file(src, dst, _target(), drand=FakeDrand(LATEST), tle=fake_tle,
                          post=tsa.post, anchors=tsa.anchors, html_copy=html)
    assert not dst.exists() and html.read_text() == "alt"


def test_unique_outputs_keeps_pair_together(tmp_path):
    p = tmp_path / "x.pytlock"
    core.html_sibling(p).write_text("")          # nur die HTML gibt es schon
    assert core.unique_outputs(p, with_html=False) == p
    assert core.unique_outputs(p, with_html=True).name == "x (1).pytlock"


# --------------------------------------------------------------------------
# Kennwort als zweites Schloss (Format v2)
# --------------------------------------------------------------------------

def _dec(dst, out, fake_tle, tsa, **kw):
    fake_tle.set_latest(LATEST + 100)
    return core.decrypt_file(dst, out, drand=FakeDrand(LATEST + 100), tle=fake_tle,
                             anchors=tsa.anchors, **kw)


def test_password_roundtrip_and_metadata(tmp_path, fake_tle, tsa):
    data = os.urandom(200_000)
    src, dst, res = _encrypt(tmp_path, fake_tle, tsa, data=data,
                             password="Jahrgang-2026!", password_hint="fi-2026")
    assert res.password and res.password_hint == "fi-2026"
    with zipfile.ZipFile(dst) as zf:
        meta = json.loads(zf.read(core.META))
        readme = zf.read(core.README).decode()
        raw_payload = zf.read(core.PAYLOAD)
    assert meta["version"] == 2
    assert meta["password"] == {"scheme": "age-scrypt", "hint": "fi-2026"}
    assert "age -d" in readme and "fi-2026" in readme
    assert "Jahrgang-2026!" not in json.dumps(meta) + readme
    # nach tlock liegt innen eine age-Kennwortdatei (fake_tle: Hülle erkennbar)
    info = core.inspect(dst, anchors=tsa.anchors)
    assert info.password_required and info.password_hint == "fi-2026"
    assert info.payload_hash_ok and len(info.stamps) == 2
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(core.PasswordRequired) as ei:
        _dec(dst, out, fake_tle, tsa)
    assert ei.value.hint == "fi-2026"
    with pytest.raises(core.WrongPasswordError):
        _dec(dst, out, fake_tle, tsa, password="falsch")
    assert not list(out.iterdir())                       # nichts geschrieben
    r = _dec(dst, out, fake_tle, tsa, password="Jahrgang-2026!")
    assert r.output.read_bytes() == data and r.original_name == "brief.txt"
    assert not list(out.glob("*.part"))
    assert raw_payload  # Chiffrat vorhanden


def test_password_not_required_before_release(tmp_path, fake_tle, tsa):
    _, dst, _ = _encrypt(tmp_path, fake_tle, tsa, password="pw")
    with pytest.raises(core.NotYet):                     # erst die Zeit, dann das Kennwort
        core.decrypt_file(dst, tmp_path, drand=FakeDrand(LATEST + 10), tle=fake_tle,
                          anchors=tsa.anchors)


def test_password_without_hint_and_v1_unchanged(tmp_path, fake_tle, tsa):
    _, dst, res = _encrypt(tmp_path, fake_tle, tsa, password="pw", password_hint="  ")
    with zipfile.ZipFile(dst) as zf:
        meta = json.loads(zf.read(core.META))
    assert meta["password"] == {"scheme": "age-scrypt"} and res.password_hint is None
    # Hinweis ohne Kennwort wird ignoriert, Container bleibt v1
    (tmp_path / "out.pytlock").unlink()
    _, dst, res = _encrypt(tmp_path, fake_tle, tsa, password_hint="fi")
    with zipfile.ZipFile(dst) as zf:
        meta = json.loads(zf.read(core.META))
    assert meta["version"] == 1 and "password" not in meta and not res.password


def test_password_folder(tmp_path, fake_tle, tsa):
    d = tmp_path / "Loesungen"
    (d / "sub").mkdir(parents=True)
    (d / "a.txt").write_text("A")
    (d / "sub" / "b.txt").write_text("B")
    dst = tmp_path / "out.pytlock"
    core.encrypt_file(d, dst, _target(), drand=FakeDrand(LATEST), tle=fake_tle,
                      post=tsa.post, anchors=tsa.anchors, password="pw")
    out = tmp_path / "out"
    out.mkdir()
    r = _dec(dst, out, fake_tle, tsa, password="pw")
    assert (r.output / "sub" / "b.txt").read_text() == "B"


def test_password_html_copy(tmp_path, fake_tle, tsa):
    src = tmp_path / "a.txt"
    src.write_text("x")
    dst = tmp_path / "a.pytlock"
    res = core.encrypt_file(src, dst, _target(), drand=FakeDrand(LATEST), tle=fake_tle,
                            post=tsa.post, anchors=tsa.anchors, password="pw",
                            password_hint="h", html_copy=tmp_path / "a.tlock.html")
    info = core.inspect(res.html_output, anchors=tsa.anchors)
    assert info.password_required and info.password_hint == "h"


def test_version_mismatch_rejected(tmp_path, fake_tle, tsa):
    _, dst, _ = _encrypt(tmp_path, fake_tle, tsa)
    with zipfile.ZipFile(dst) as zf:
        items = {n: zf.read(n) for n in zf.namelist()}
    meta = json.loads(items[core.META])
    meta["version"] = 2                                   # v2 ohne Kennwortangabe
    items[core.META] = json.dumps(meta).encode()
    bad = tmp_path / "bad.pytlock"
    with zipfile.ZipFile(bad, "w") as zf:
        for n, b in items.items():
            zf.writestr(n, b)
    with pytest.raises(core.FormatError):
        core.inspect(bad)
