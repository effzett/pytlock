#!/usr/bin/env bash
# Baut src/pytlock/data/sfx/tlock-bundle.js aus den gepinnten npm-Paketen.
# Aufruf im Projektwurzelverzeichnis:  packaging/sfx-js/build.sh
# Danach den neuen SHA-256 in src/pytlock/data/sfx/BUNDLE.txt eintragen
# (das Skript gibt ihn aus); tests/test_sfx.py prüft ihn.
set -euo pipefail
cd "$(dirname "$0")"
npm ci --no-audit --no-fund
npx esbuild entry.mjs --bundle --format=iife --global-name=tlockjs --minify \
  --target=es2020 --platform=browser --pure:console.log --legal-comments=none \
  --outfile=../../src/pytlock/data/sfx/tlock-bundle.js
sha256sum ../../src/pytlock/data/sfx/tlock-bundle.js 2>/dev/null \
  || shasum -a 256 ../../src/pytlock/data/sfx/tlock-bundle.js
