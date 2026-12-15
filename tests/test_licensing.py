"""Lizenzpflichten Qt/PySide6 (LGPL-3.0): Über-Dialog, Paket-Check, Lizenzliste,
Versionskopplung zwischen constraints.txt, Workflows und Programm."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("pytestqt")

import PySide6  # noqa: E402

from pytlock import __version__, strings as S  # noqa: E402
from pytlock.config import Settings  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "packaging"
sys.path.insert(0, str(PKG))
import check_qt_bundle  # noqa: E402


@pytest.fixture(autouse=True)
def _german_afterwards():
    yield
    S.set_language("de")


# --- Über-Dialog und Hilfe-Menü ------------------------------------------------

def test_about_text_names_qt_lgpl_and_source(qtbot):
    from pytlock.gui import about
    html = about.about_html()
    assert f"pytlock {__version__}" in html
    assert "LGPL-3.0" in html and "MIT" in html
    assert f"qt-src-{PySide6.__version__}" in html
    assert S.APP_CONTACT in html
    S.set_language("en")
    html_en = about.about_html()
    assert "Lesser General Public License" in html_en and "Uses Qt" in html_en


def test_license_location_in_bundle_and_from_source(tmp_path, monkeypatch):
    from pytlock.gui import about
    url, name = about.license_location()            # nicht eingefroren: GitHub
    assert url.startswith(about.REPO) and name == "THIRD_PARTY.txt"
    (tmp_path / "THIRD_PARTY_LICENSES.txt").write_text("x")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    url, name = about.license_location()
    assert url.startswith("file:") and name == "THIRD_PARTY_LICENSES.txt"


def test_help_menu_and_language_switch(qtbot, monkeypatch):
    from pytlock.gui.app import MainWindow
    monkeypatch.setattr(Settings, "save_language", staticmethod(lambda code: None))
    w = MainWindow(Settings())
    qtbot.addWidget(w)
    titles = [a.text() for a in w.menuBar().actions()]
    assert "Hilfe" in titles
    assert [a.text() for a in w.help_menu.actions()] == [
        "Über pytlock …", "Lizenzen von Drittsoftware …", "Über Qt …"]
    assert w.about_qt_action.menuRole() == w.about_qt_action.MenuRole.AboutQtRole
    assert w.change_language("en")
    assert w.help_menu.title() == "Help"
    assert w.about_action.text() == "About pytlock …"
    assert w.licenses_action.text() == "Third-party licenses …"


def test_show_licenses_reports_failure(qtbot, monkeypatch):
    from pytlock.gui import about
    from pytlock.gui.app import MainWindow
    w = MainWindow(Settings())
    qtbot.addWidget(w)
    told = []
    monkeypatch.setattr(about, "open_licenses", lambda: False)
    monkeypatch.setattr(w, "inform", told.append)
    assert w.show_licenses() is False
    assert told and "THIRD_PARTY" in told[0]


# --- Paket-Check ---------------------------------------------------------------

def _touch(root: Path, *rel: str) -> None:
    for r in rel:
        p = root / r
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")


def test_bundle_check_accepts_lgpl_modules(tmp_path, capsys):
    _touch(tmp_path, "pytlock/_internal/PySide6/Qt6Core.dll",
           "pytlock/_internal/PySide6/Qt6Widgets.dll",
           "pytlock/_internal/PySide6/QtGui.pyd",
           "pytlock/_internal/PySide6/Qt/lib/libQt6WaylandClient.so.6",
           "pytlock.app/Contents/Frameworks/PySide6/Qt/lib/QtSvg.framework/QtSvg",
           "pytlock/_internal/PySide6/plugins/imageformats/qwebp.dll")
    assert check_qt_bundle.main(["x", str(tmp_path)]) == 0


@pytest.mark.parametrize("bad", [
    "PySide6/Qt6VirtualKeyboard.dll",
    "PySide6/plugins/platforminputcontexts/libqtvirtualkeyboardplugin.so",
    "PySide6/Qt/lib/libQt6Quick.so.6",
    "PySide6/Qt/lib/QtCharts.framework/QtCharts",
])
def test_bundle_check_rejects_gpl_and_unknown(tmp_path, bad):
    _touch(tmp_path, "PySide6/Qt6Core.dll", bad)
    assert check_qt_bundle.main(["x", str(tmp_path)]) == 1


def test_bundle_check_needs_qt(tmp_path):
    assert check_qt_bundle.main(["x", str(tmp_path)]) == 1


# --- Lizenzliste ---------------------------------------------------------------

def test_collect_licenses_without_tle():
    r = subprocess.run([sys.executable, str(PKG / "collect_licenses.py")],
                       capture_output=True, text=True, encoding="utf-8", check=True)
    out = r.stdout
    qt = PySide6.__version__
    assert "LGPL-3.0" in out and f"qt-src-{qt}" in out
    assert "_internal/PySide6" in out and "Contents/Frameworks/PySide6" in out
    for pkg in ("cryptography", "asn1crypto", "certifi", "shiboken6"):
        assert re.search(rf"^{pkg} \S+ – ", out, re.M | re.I), pkg
    assert "tle (drand/tlock)" in out          # handgepflegte Übersicht


def test_go_module_parsing_and_escaping():
    import collect_licenses as cl
    assert cl.escape_module("github.com/BurntSushi/toml") == "github.com/!burnt!sushi/toml"


# --- Versionskopplung ----------------------------------------------------------

def _pinned() -> str:
    m = re.search(r"^PySide6-Essentials==(\S+)$",
                  (PKG / "constraints.txt").read_text(), re.M)
    assert m, "PySide6-Essentials fehlt in packaging/constraints.txt"
    return m.group(1)


def test_constraints_pin_three_part_qt_version():
    v = _pinned()
    assert re.fullmatch(r"\d+\.\d+\.\d+", v), v      # Format der qt.io-Archive
    sh = re.search(r"^shiboken6==(\S+)$", (PKG / "constraints.txt").read_text(), re.M)
    assert sh and sh.group(1) == v


def test_workflows_use_constraints_and_check_bundle():
    rel = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for text in (rel, ci):
        assert "-c packaging/constraints.txt" in text
    assert "check_qt_bundle.py dist" in rel
    assert "collect_licenses.py --tle" in rel
    assert "qt-src-$QT" in rel
    qs = (ROOT / ".github" / "workflows" / "qt-sources.yml").read_text(encoding="utf-8")
    assert "check_qt_bundle.py" in qs and "pyside-setup-everywhere-src" in qs


def test_pyproject_uses_essentials_only():
    py = (ROOT / "pyproject.toml").read_text()
    assert '"PySide6-Essentials' in py
    assert not re.search(r'"PySide6[><=]', py)      # Vollpaket zieht Addons (GPL-Teile)


def test_license_texts_present():
    for f in ("LGPL-3.0.txt", "GPL-3.0.txt", "ICU-73.txt"):
        assert (PKG / "licenses" / f).stat().st_size > 5000, f
    assert "LESSER GENERAL PUBLIC LICENSE" in (PKG / "licenses" / "LGPL-3.0.txt").read_text()


def test_go_modules_from_buildinfo(tmp_path, monkeypatch):
    """``go version -m`` auswerten (inkl. Ersetzung) und Lizenzen im Modul-Cache finden."""
    import collect_licenses as cl
    out = ("vendor/tle/tle: go1.25.5\n"
           "\tpath\tgithub.com/drand/tlock/cmd/tle\n"
           "\tmod\tgithub.com/drand/tlock\tv1.2.0\th1:abc=\n"
           "\tdep\tfilippo.io/age\tv1.2.1\th1:def=\n"
           "\tdep\tgithub.com/BurntSushi/toml\tv1.0.0\th1:x=\n"
           "\t=>\tgithub.com/BurntSushi/toml\tv1.1.0\th1:y=\n"
           "\tbuild\tCGO_ENABLED=0\n")
    monkeypatch.setattr(cl.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        a, 0, stdout=out, stderr=""))
    gover, mods = cl.go_modules(Path("tle"))
    assert gover == "go1.25.5"
    assert mods == [("github.com/drand/tlock", "v1.2.0"), ("filippo.io/age", "v1.2.1"),
                    ("github.com/BurntSushi/toml", "v1.1.0")]
    d = tmp_path / "github.com" / "!burnt!sushi" / "toml@v1.1.0"
    d.mkdir(parents=True)
    (d / "COPYING").write_text("MIT text")
    (d / "main.go").write_text("package toml")
    assert cl.module_license_texts(tmp_path, "github.com/BurntSushi/toml", "v1.1.0") == [
        ("COPYING", "MIT text")]
    assert cl.module_license_texts(tmp_path, "filippo.io/age", "v1.2.1") == []
