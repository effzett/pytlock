"""Startpunkt der gepackten App: mit Argumenten Kommandozeile, sonst Oberfläche.

Die Release-Pakete enthalten nur ein Programm. Wer es ohne Argumente startet
(Doppelklick, Startmenü, Dock), bekommt die GUI; wer im Terminal Argumente
mitgibt, die Kommandozeile. Ein Programm, dessen Name auf „-cli“ endet
(Windows: pytlock-cli.exe), startet immer die Kommandozeile.
"""
from __future__ import annotations

import os
import sys


def _cli_args(argv: list[str]) -> list[str]:
    # macOS hängt beim Start aus dem Finder ältere Versionen ein „-psn_…“ an.
    return [a for a in argv[1:] if not a.startswith("-psn_")]


def wants_cli(argv: list[str], executable: str) -> bool:
    stem = os.path.splitext(os.path.basename(executable))[0].lower()
    return stem.endswith("-cli") or bool(_cli_args(argv))


def _windows_console() -> None:
    """Unter Windows: Ausgabe ins Terminal bringen und UTF-8 erzwingen."""
    import ctypes
    k32 = ctypes.windll.kernel32
    if sys.stdout is None or sys.stderr is None:
        # Fensterprogramm (pytlock.exe) im Terminal aufgerufen: an dessen Konsole hängen
        if k32.AttachConsole(-1):  # ATTACH_PARENT_PROCESS
            out = open("CONOUT$", "w", encoding="utf-8", errors="replace", buffering=1)
            sys.stdout = sys.stdout or out
            sys.stderr = sys.stderr or out
            print()   # die Eingabeaufforderung steht schon in der Zeile
        else:
            devnull = open(os.devnull, "w", encoding="utf-8")
            sys.stdout = sys.stdout or devnull
            sys.stderr = sys.stderr or devnull
    k32.SetConsoleOutputCP(65001)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv: list[str] | None = None, executable: str | None = None) -> int:
    argv = sys.argv if argv is None else argv
    executable = sys.executable if executable is None else executable
    if wants_cli(argv, executable):
        if sys.platform == "win32":
            _windows_console()
        from .cli import main as cli_main
        return cli_main(_cli_args(argv))
    from .gui.app import main as gui_main
    return gui_main()
