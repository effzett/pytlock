"""Erzeugt aus packaging/icons/pytlock.svg alle Icon-Formate.

Aufruf im Projektwurzelverzeichnis (braucht rsvg-convert und Pillow):
    python scripts/make_icons.py

Ergebnis (wird eingecheckt, damit CI kein rsvg-convert braucht):
    packaging/icons/pytlock.icns        macOS (Bundle-Icon, mit Apple-Rand)
    packaging/icons/pytlock.ico         Windows (exe, Setup)
    packaging/icons/hicolor/<n>x<n>.png Linux (16 … 512)
    packaging/icons/pytlock-tight.svg   Linux scalable, ohne Rand
    src/pytlock/data/icon/pytlock.png   Fenster-Icon der GUI (256 px)

macOS erwartet den Rand des Apple-Rasters (824 px Inhalt in 1024 px).
Windows und Linux zeigen Icons ohne Rand, sonst wirken sie bei 16/32 px winzig;
dafür wird der viewBox auf den Inhalt beschnitten.
"""
import io
import subprocess
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ICONS = ROOT / "packaging" / "icons"
SVG = ICONS / "pytlock.svg"


def render(svg: Path, size: int) -> Image.Image:
    png = subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), str(svg)],
                         check=True, capture_output=True).stdout
    return Image.open(io.BytesIO(png)).convert("RGBA")


def main() -> None:
    tight = ICONS / "pytlock-tight.svg"
    src = SVG.read_text(encoding="utf-8")
    tight.write_text(src.replace('viewBox="0 0 1024 1024"', 'viewBox="92 92 840 840"'),
                     encoding="utf-8")

    # macOS: .icns mit Rand
    render(SVG, 1024).save(ICONS / "pytlock.icns",
                           append_images=[render(SVG, s) for s in (16, 32, 64, 128, 256, 512)])

    # Windows: .ico ohne Rand
    sizes = [16, 24, 32, 48, 64, 128, 256]
    big = render(tight, 256)
    big.save(ICONS / "pytlock.ico", sizes=[(s, s) for s in sizes],
             append_images=[render(tight, s) for s in sizes[:-1]])

    # Linux: hicolor-PNGs ohne Rand
    hc = ICONS / "hicolor"
    hc.mkdir(exist_ok=True)
    for s in (16, 24, 32, 48, 64, 128, 256, 512):
        render(tight, s).save(hc / f"{s}x{s}.png", optimize=False)

    # GUI-Fenster-Icon
    out = ROOT / "src" / "pytlock" / "data" / "icon"
    out.mkdir(parents=True, exist_ok=True)
    render(tight, 256).save(out / "pytlock.png")
    print("Icons erzeugt in", ICONS)


if __name__ == "__main__":
    main()
