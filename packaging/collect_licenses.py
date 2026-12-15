#!/usr/bin/env python3
"""Erzeugt THIRD_PARTY_LICENSES.txt passend zum gebauten Paket.

Wird in der Release-CI vor PyInstaller aufgerufen, damit Versionen und
Lizenztexte immer zu dem passen, was tatsächlich im Paket steckt:

    python packaging/collect_licenses.py --tle vendor/tle/tle > THIRD_PARTY_LICENSES.txt

Inhalt:
  1. Hinweis nach LGPL-3.0 zu Qt/PySide6 (Version, Austausch, Quellcode)
  2. Handgepflegte Angaben aus packaging/THIRD_PARTY.txt
  3. Python-Laufzeit und alle mitgelieferten Python-Pakete mit Lizenztexten
  4. tle und alle darin einkompilierten Go-Module mit Lizenztexten
  5. ICU (nur im Linux-Paket enthalten)

Ohne --tle (lokal) fehlt Abschnitt 4; die CI ruft das Skript immer mit --tle auf.
"""
from __future__ import annotations

import argparse
import platform
import re
import subprocess
import sys
import sysconfig
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/effzett/pytlock"
# Python-Pakete, die im Programm stecken (Laufzeitabhängigkeiten aus pyproject.toml)
ROOTS = ["PySide6-Essentials", "asn1crypto", "cryptography", "certifi"]
# Diese Pakete werden nur zum Bauen/Testen gebraucht und landen nicht im Paket
NOT_BUNDLED = {"pip", "setuptools", "wheel"}
LICENSE_NAME = re.compile(r"^(licen[cs]e|copying|notice|unlicense|authors)([-._].*)?$", re.I)
SEP = "=" * 78


def qt_version() -> str:
    try:
        return metadata.version("PySide6-Essentials")
    except metadata.PackageNotFoundError:
        return metadata.version("PySide6")


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def closure(names: list[str]) -> dict[str, metadata.Distribution]:
    """Pakete einschließlich aller Abhängigkeiten (ohne optionale Extras)."""
    seen: dict[str, metadata.Distribution] = {}
    todo = list(names)
    while todo:
        n = todo.pop()
        try:
            d = metadata.distribution(n)
        except metadata.PackageNotFoundError:
            continue
        key = norm(d.metadata["Name"])
        if key in seen or key in NOT_BUNDLED:
            continue
        seen[key] = d
        for req in d.requires or []:
            if "extra ==" in req:
                continue
            todo.append(re.split(r"[\s;\[<>=!~(]", req, maxsplit=1)[0])
    return dict(sorted(seen.items()))


def dist_license_texts(d: metadata.Distribution) -> list[tuple[str, str]]:
    out = []
    for f in d.files or []:
        s = str(f).replace("\\", "/")
        if ".dist-info/" not in s:
            continue
        name = s.rsplit("/", 1)[-1]
        if "/licenses/" in s or LICENSE_NAME.match(name):
            p = Path(d.locate_file(f))
            if p.is_file():
                out.append((name, p.read_text(encoding="utf-8", errors="replace")))
    return out


def python_license() -> str | None:
    for base in (sysconfig.get_paths()["stdlib"], sys.base_prefix):
        p = Path(base) / "LICENSE.txt"
        if p.is_file():
            return p.read_text(encoding="utf-8", errors="replace")
    return None


# --- Go (tle) -----------------------------------------------------------------

def go_env(var: str) -> str:
    return subprocess.run(["go", "env", var], check=True, capture_output=True,
                          text=True).stdout.strip()


def go_modules(binary: Path) -> tuple[str, list[tuple[str, str]]]:
    """Go-Version und (Modul, Version) aller einkompilierten Module laut
    ``go version -m``; Ersetzungen (=>) werden berücksichtigt."""
    out = subprocess.run(["go", "version", "-m", str(binary)], check=True,
                         capture_output=True, text=True).stdout
    lines = out.splitlines()
    gover = lines[0].split(":", 1)[1].strip() if lines else "?"
    mods: list[tuple[str, str]] = []
    for line in lines[1:]:
        parts = line.strip().split("\t")
        if parts[0] in ("mod", "dep") and len(parts) >= 3:
            mods.append((parts[1], parts[2]))
        elif parts[0] == "=>" and len(parts) >= 3 and mods:
            mods[-1] = (parts[1], parts[2])
    return gover, mods


def escape_module(path: str) -> str:
    # Großbuchstaben stehen im Modul-Cache als "!" + Kleinbuchstabe
    return re.sub(r"[A-Z]", lambda m: "!" + m.group(0).lower(), path)


def module_license_texts(modcache: Path, mod: str, ver: str) -> list[tuple[str, str]]:
    d = modcache / f"{escape_module(mod)}@{escape_module(ver)}"
    if not d.is_dir():
        return []
    return [(p.name, p.read_text(encoding="utf-8", errors="replace"))
            for p in sorted(d.iterdir()) if p.is_file() and LICENSE_NAME.match(p.name)]


# --- Ausgabe ------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tle", type=Path, help="gebautes tle-Binary (Go-Module auslesen)")
    args = ap.parse_args()

    qt = qt_version()
    out: list[str] = []
    w = out.append
    w("pytlock – Lizenzen von Drittsoftware / Third-party licenses")
    w(SEP)
    w("")
    w("pytlock selbst steht unter der MIT-Lizenz (siehe LICENSE).")
    w("pytlock itself is licensed under the MIT License (see LICENSE).")
    w("")
    w("HINWEIS NACH LGPL-3.0 / NOTICE UNDER LGPL-3.0")
    w("-" * 45)
    w(f"Dieses Programm verwendet Qt 6 und Qt for Python (PySide6, Shiboken6) in")
    w(f"Version {qt}. Sie stehen unter der GNU Lesser General Public License")
    w("Version 3 (LGPL-3.0); Kopien der LGPL-3.0 und der GNU GPL Version 3 liegen")
    w("bei (LGPL-3.0.txt, GPL-3.0.txt).")
    w("")
    w("Qt und PySide6 sind unverändert und dynamisch eingebunden. Sie liegen als")
    w("eigene Dateien im Programmordner und können durch eine eigene, schnittstellen-")
    w("kompatible Version ersetzt werden, indem man die Dateien austauscht:")
    w("  Windows, Linux: Ordner _internal/PySide6")
    w("  macOS:          pytlock.app/Contents/Frameworks/PySide6")
    w("")
    w("Den vollständigen Quellcode der mitgelieferten Qt- und PySide6-Version gibt es")
    w(f"unter {REPO}/releases/tag/qt-src-{qt}")
    w("Er bleibt dort verfügbar, solange diese Programmversion verteilt wird.")
    w("")
    w(f"This program uses Qt 6 and Qt for Python (PySide6, Shiboken6) {qt} under the")
    w("LGPL-3.0, unmodified and dynamically linked (replaceable files, see above).")
    w(f"Complete corresponding source code: {REPO}/releases/tag/qt-src-{qt}")
    w("")
    w(f"Erstellt für / built for: {platform.system()} {platform.machine()}, "
      f"Python {platform.python_version()}")
    w("")

    w(SEP)
    w("ÜBERSICHT / OVERVIEW")
    w(SEP)
    w((ROOT / "packaging" / "THIRD_PARTY.txt").read_text(encoding="utf-8").rstrip())
    w("")

    # Python
    dists = closure(ROOTS)
    w(SEP)
    w("PYTHON-LAUFZEIT UND -PAKETE / PYTHON RUNTIME AND PACKAGES")
    w(SEP)
    w(f"Python {platform.python_version()} – PSF-2.0")
    for key, d in dists.items():
        meta = d.metadata
        lic = meta.get("License-Expression") or meta.get("License") or ""
        lic = lic.strip().splitlines()[0] if lic.strip() else "siehe Lizenztext"
        w(f"{meta['Name']} {d.version} – {lic[:100]}")
    w("")
    py = python_license()
    if py:
        w("-" * 78)
        w(f"Python {platform.python_version()} – LICENSE.txt")
        w("-" * 78)
        w(py.rstrip())
        w("")
    for key, d in dists.items():
        for name, text in dist_license_texts(d):
            w("-" * 78)
            w(f"{d.metadata['Name']} {d.version} – {name}")
            w("-" * 78)
            w(text.rstrip())
            w("")

    # Go
    if args.tle:
        gover, mods = go_modules(args.tle)
        modcache = Path(go_env("GOMODCACHE"))
        w(SEP)
        w(f"tle UND EINKOMPILIERTE GO-MODULE / tle AND COMPILED-IN GO MODULES ({gover})")
        w(SEP)
        for mod, ver in mods:
            w(f"{mod} {ver}")
        w("")
        goroot_lic = Path(go_env("GOROOT")) / "LICENSE"
        if goroot_lic.is_file():
            w("-" * 78)
            w(f"Go-Standardbibliothek ({gover}) – LICENSE")
            w("-" * 78)
            w(goroot_lic.read_text(encoding="utf-8").rstrip())
            w("")
        missing = []
        for mod, ver in mods:
            texts = module_license_texts(modcache, mod, ver)
            if not texts:
                missing.append(f"{mod} {ver}")
            for name, text in texts:
                w("-" * 78)
                w(f"{mod} {ver} – {name}")
                w("-" * 78)
                w(text.rstrip())
                w("")
        if missing:
            print("::error::Keine Lizenzdatei im Go-Modul-Cache für: " + ", ".join(missing),
                  file=sys.stderr)
            return 1

    # ICU: nur die Linux-Wheels von PySide6 bringen ICU mit
    icu = sorted({m.group(1) for p in Path(metadata.distribution("PySide6-Essentials")
                                            .locate_file("PySide6")).rglob("libicuuc.so.*")
                  if (m := re.search(r"libicuuc\.so\.(\d+)", p.name))})
    if icu:
        lic = ROOT / "packaging" / "licenses" / f"ICU-{icu[0]}.txt"
        if len(icu) != 1 or not lic.is_file():
            print(f"::error::ICU-Version {icu} im Paket, Lizenztext {lic.name} fehlt",
                  file=sys.stderr)
            return 1
        w(SEP)
        w(f"ICU {icu[0]} (International Components for Unicode, mit Qt im Linux-Paket)")
        w(SEP)
        w(lic.read_text(encoding="utf-8").rstrip())
        w("")

    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
