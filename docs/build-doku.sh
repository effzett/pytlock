#!/usr/bin/env bash
# Baut docs/pytlock-doku.pdf mit pdflatex (über latexmk) und räumt danach auf.
# Ist Frutiger für pdflatex installiert (frutiger.sty), wird sie verwendet,
# sonst Latin Modern. Aufruf aus dem Projektverzeichnis: docs/build-doku.sh
set -euo pipefail
cd "$(dirname "$0")"
version=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' ../src/pytlock/__init__.py)
printf '\\newcommand{\\pytlockversion}{%s}\n' "$version" > version.tex
if ! latexmk -pdf -interaction=nonstopmode -halt-on-error pytlock-doku.tex >/dev/null 2>&1; then
  echo "Fehler beim Übersetzen. Ende des Logs:" >&2
  tail -30 pytlock-doku.log >&2
  exit 1
fi
if grep -q "frutiger.sty" pytlock-doku.log; then
  font="Frutiger"
else
  font="Latin Modern (frutiger.sty nicht gefunden)"
fi
overfull=$(grep -c "^Overfull" pytlock-doku.log || true)
pages=$(grep -o "Output written on .*(\([0-9]*\) page" pytlock-doku.log | grep -o "([0-9]*" | tr -d '(' || true)
grep "^Overfull" pytlock-doku.log || true
latexmk -c pytlock-doku.tex >/dev/null 2>&1
rm -f pytlock-doku.fdb_latexmk pytlock-doku.fls version.tex
echo "pytlock-doku.pdf erstellt (Version $version): ${pages:-?} Seiten, Schrift: $font, überlange Zeilen: $overfull"
