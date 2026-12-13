// Führt die in einer pytlock-HTML-Datei eingebetteten Skripte unter Node aus
// (genau der ausgelieferte Code) und entschlüsselt den Container.
// Aufruf: node run_sfx.cjs <datei.tlock.html> <ausgabe> [relay-override]
// Ausgabe: eine JSON-Zeile mit dem Ergebnis.
'use strict';
const fs = require('fs');
const vm = require('vm');

const [, , htmlPath, outPath, relay] = process.argv;
const html = fs.readFileSync(htmlPath, 'utf8');

function block(re) {
  const m = html.match(re);
  if (!m) throw new Error('Block fehlt: ' + re);
  return m[1];
}
const pins = JSON.parse(block(/<script type="application\/json" id="pytlock-pins">([\s\S]*?)<\/script>/));
if (relay) pins.relays = [relay];
const containerB64 = block(/<script type="application\/octet-stream" id="pytlock-container">([\s\S]*?)<\/script>/);
const inline = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
// inline[0] = tlock-js, inline[1] = sfx-core, inline[2] = Seitenlogik (DOM, hier nicht)
const ctx = { atob, TextDecoder, TextEncoder, fetch, console: { log() {}, error: console.error },
              setTimeout, clearTimeout, Uint8Array, DataView, Promise };
ctx.globalThis = ctx; ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(inline[0], ctx, { filename: 'tlock-bundle.js' });
vm.runInContext(inline[1], ctx, { filename: 'sfx-core.js' });
const S = ctx.pytlockSfx;

(async () => {
  const res = { ok: false };
  try {
    const opened = S.openContainer(S.b64ToBytes(containerB64), pins);
    res.payloadOk = opened.payloadOk;
    res.round = opened.meta.drand.round;
    const client = await S.connect(pins);
    const st = await S.status(client, opened.meta);
    Object.assign(res, { ready: st.ready, latest: st.latest, remaining: st.remaining });
    if (st.ready) {
      res.needsPassword = S.needsPassword(opened);
      res.hint = S.passwordHint(opened);
      const r = await S.decrypt(client, opened, null, process.env.PYTLOCK_TEST_PW || undefined);
      fs.writeFileSync(outPath, Buffer.from(r.bytes));
      res.filename = r.filename;
      res.size = r.bytes.length;
    }
    res.ok = true;
  } catch (e) {
    res.error = String(e && e.message || e);
    res.code = (e && e.code) || null;
  }
  // Sofort beenden: offene Anfragen an tote/stumme Relays (parallele Abfrage)
  // sollen den Testlauf nicht aufhalten – im Browser stören sie nicht.
  process.stdout.write(JSON.stringify(res) + '\n', () => process.exit(0));
})();
