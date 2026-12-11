"""Selbstentschlüsselnde HTML-Datei: Erzeugen, Erkennen, Auspacken (ohne Browser)."""
import io
import zipfile
from datetime import timedelta

import pytest

from conftest import FakeDrand
from pytlock import core, sfx
from pytlock.drand import QUICKNET

LATEST = 20_000_000


def _target():
    return QUICKNET.round_time(LATEST + 100) - timedelta(seconds=1)


def _encrypt_sfx(tmp_path, fake_tle, tsa, data=b"geheim\n"):
    src = tmp_path / "brief.txt"
    src.write_bytes(data)
    dst = tmp_path / ("out" + sfx.SUFFIX)
    res = core.encrypt_file(src, dst, _target(), drand=FakeDrand(LATEST), tle=fake_tle,
                            post=tsa.post, anchors=tsa.anchors, self_decrypting=True)
    return src, dst, res


def test_encrypt_writes_single_html(tmp_path, fake_tle, tsa):
    src, dst, res = _encrypt_sfx(tmp_path, fake_tle, tsa)
    assert res.output == dst
    assert sfx.is_sfx(dst)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["brief.txt", dst.name]
    html = dst.read_text(encoding="utf-8")
    for token in ("@@VERSION@@", "@@PINS@@", "@@ICON@@", "@@CONTAINER@@", "@@CONNECT@@",
                  "/*@@TLOCKJS@@*/", "/*@@CORE@@*/"):
        assert token not in html
    assert QUICKNET.chain_hash in html and QUICKNET.public_key in html
    assert "connect-src https:;" in html
    assert "brief.txt" not in html  # Originalname nur zeitgesperrt


def test_embedded_container_is_unchanged_zip(tmp_path, fake_tle, tsa):
    _, dst, _ = _encrypt_sfx(tmp_path, fake_tle, tsa)
    buf = io.BytesIO()
    sfx.extract(dst, buf)
    with zipfile.ZipFile(buf) as zf:
        assert {core.META, core.PAYLOAD, core.SECRET} <= set(zf.namelist())
        assert all(i.compress_type == zipfile.ZIP_STORED for i in zf.infolist())


def test_inspect_and_decrypt_html(tmp_path, fake_tle, tsa):
    src, dst, res = _encrypt_sfx(tmp_path, fake_tle, tsa, data=bytes(range(256)) * 50)
    info = core.inspect(dst, anchors=tsa.anchors)
    assert info.round == res.round and info.payload_hash_ok
    out = tmp_path / "o"
    out.mkdir()
    fake_tle.set_latest(LATEST + 100)
    r = core.decrypt_file(dst, out, drand=FakeDrand(LATEST + 100), tle=fake_tle,
                          anchors=tsa.anchors)
    assert r.output.read_bytes() == src.read_bytes()
    assert r.original_name == "brief.txt"


def test_too_large_is_rejected_before_any_output(tmp_path, fake_tle, tsa, monkeypatch):
    monkeypatch.setattr(sfx, "MAX_SOURCE_SIZE", 10)
    with pytest.raises(core.PytlockError, match="zu groß"):
        _encrypt_sfx(tmp_path, fake_tle, tsa, data=b"x" * 11)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["brief.txt"]


def test_failure_leaves_no_partial_files(tmp_path, fake_tle, tsa, monkeypatch):
    def boom(*a, **k):
        raise OSError("Platte voll")
    monkeypatch.setattr(sfx, "wrap", boom)
    with pytest.raises(OSError):
        _encrypt_sfx(tmp_path, fake_tle, tsa)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["brief.txt"]


def test_extract_rejects_other_files(tmp_path):
    p = tmp_path / "x.html"
    p.write_text("<html></html>")
    assert not sfx.is_sfx(p)
    with pytest.raises(sfx.SfxError):
        sfx.extract(p, io.BytesIO())
    with pytest.raises(core.FormatError):
        core.inspect(p)


def test_default_output_name():
    t = QUICKNET.round_time(LATEST)
    assert core.default_output_name(t).endswith("Z.pytlock")
    assert core.default_output_name(t, self_decrypting=True).endswith("Z.tlock.html")


def test_bundle_checksum_matches_record():
    """tlock-bundle.js darf sich nur zusammen mit BUNDLE.txt ändern."""
    import hashlib
    import re
    from importlib import resources
    d = resources.files("pytlock") / "data" / "sfx"
    actual = hashlib.sha256((d / "tlock-bundle.js").read_bytes()).hexdigest()
    recorded = re.search(r"SHA-256: ([0-9a-f]{64})", (d / "BUNDLE.txt").read_text()).group(1)
    assert actual == recorded


@pytest.mark.parametrize("chunk", [1, 3, 7, 64, 4096])
def test_extract_streaming_with_awkward_block_sizes(tmp_path, fake_tle, tsa, chunk):
    """Marken und Base64 über Blockgrenzen hinweg; Ergebnis bytegleich."""
    _, dst, _ = _encrypt_sfx(tmp_path, fake_tle, tsa, data=bytes(range(256)) * 40)
    import base64
    import re
    html = dst.read_bytes()
    b64 = html.split(b'id="pytlock-container">', 1)[1].split(b"</script>", 1)[0]
    expected = base64.b64decode(re.sub(rb"\s+", b"", b64))   # unabhängige Referenz
    got = io.BytesIO()
    n = sfx.extract(dst, got, chunk_size=chunk)
    assert got.getvalue() == expected and n == len(expected)
    with zipfile.ZipFile(got) as zf:
        assert zf.testzip() is None


def test_extract_rejects_truncated_file(tmp_path, fake_tle, tsa):
    _, dst, _ = _encrypt_sfx(tmp_path, fake_tle, tsa)
    data = dst.read_bytes()
    cut = tmp_path / ("cut" + sfx.SUFFIX)
    cut.write_bytes(data[: data.index(b'id="pytlock-container">') + 200])
    with pytest.raises(sfx.SfxError):
        sfx.extract(cut, io.BytesIO())
