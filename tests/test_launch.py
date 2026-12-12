"""Start-Weiche der gepackten App: GUI ohne Argumente, sonst Kommandozeile."""
import subprocess
import sys

import pytest

from pytlock import __version__, launch


@pytest.mark.parametrize("argv,exe,cli", [
    (["pytlock"], "/Applications/pytlock.app/Contents/MacOS/pytlock", False),
    (["pytlock", "-psn_0_12345"], "/Applications/pytlock.app/Contents/MacOS/pytlock", False),
    (["pytlock", "--version"], "/opt/pytlock/pytlock", True),
    (["pytlock", "series", "show", "x"], r"C:\Programme\pytlock\pytlock.exe", True),
    (["pytlock-cli"], r"C:\Programme\pytlock\pytlock-cli.exe", True),
    (["pytlock-cli"], r"C:\Programme\pytlock\PYTLOCK-CLI.EXE", True),
])
def test_wants_cli(argv, exe, cli):
    assert launch.wants_cli(argv, exe) is cli


def test_main_runs_cli_without_psn(monkeypatch):
    seen = []
    monkeypatch.setattr("pytlock.cli.main", lambda args: seen.append(args) or 7)
    assert launch.main(["pytlock", "-psn_0_1", "info", "a.pytlock"], "/x/pytlock") == 7
    assert seen == [["info", "a.pytlock"]]


def test_main_starts_gui_without_args(monkeypatch):
    pytest.importorskip("PySide6")
    monkeypatch.setattr("pytlock.gui.app.main", lambda: 3)
    monkeypatch.setattr("pytlock.cli.main", lambda args: pytest.fail("CLI gestartet"))
    assert launch.main(["pytlock"], "/x/pytlock") == 3


def test_python_m_pytlock_version():
    out = subprocess.run([sys.executable, "-m", "pytlock", "--version"],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0 and out.stdout.strip() == f"pytlock {__version__}"
