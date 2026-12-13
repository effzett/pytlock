// Entschlüsselt eine age-Kennwortdatei mit dem Code der HTML-Seite
// (tlock-bundle.js + sfx-core.js) – Gegenprobe zu pytlock/agepw.py.
// Aufruf: node run_age.cjs <bundle.js> <sfx-core.js> <datei.age> <kennwortdatei>
// Ausgabe: eine JSON-Zeile {ok, sha256 | code, error}
'use strict';
const fs = require('fs');
const vm = require('vm');
const [, , bundle, core, file, pwFile] = process.argv;
const ctx = { atob, TextDecoder, TextEncoder, console, setTimeout, clearTimeout, Uint8Array,
              DataView, Promise };
ctx.globalThis = ctx; ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(bundle, 'utf8'), ctx);
vm.runInContext(fs.readFileSync(core, 'utf8'), ctx);
const S = ctx.pytlockSfx;
const data = new Uint8Array(fs.readFileSync(file));
const pw = fs.readFileSync(pwFile, 'utf8');
S.ageScryptDecrypt(data, pw).then(
  (out) => console.log(JSON.stringify({ ok: true, sha256: S.sha256hex(out), size: out.length })),
  (e) => console.log(JSON.stringify({ ok: false, code: e.code || null, error: String(e.message) })));
