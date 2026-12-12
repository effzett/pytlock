// Führt die komplette Seitenlogik einer pytlock-HTML-Datei unter Node aus,
// mit einer minimalen DOM-Attrappe und einer vorgegebenen Browsersprache.
// drand wird nicht erreicht (connect schlägt fehl) – geprüft werden Texte,
// Sprache und dass die Seite ohne Laufzeitfehler durchläuft.
// Aufruf: node run_page.cjs <datei.tlock.html> <browsersprache, z. B. en-US>
'use strict';
const fs = require('fs');
const vm = require('vm');

const [, , htmlPath, browserLang] = process.argv;
const html = fs.readFileSync(htmlPath, 'utf8');
const block = (re) => { const m = html.match(re); if (!m) throw new Error('Block fehlt: ' + re); return m[1]; };

// Elemente mit id oder data-i18n* aus dem HTML-Text
const body = html.split('<body>')[1].split('<script')[0];
const elements = [];
const byId = {};
function makeEl(tag, attrs) {
  const el = {
    tagName: tag, attrs, textContent: '', hidden: 'hidden' in attrs,
    className: attrs['class'] || '', children: [], listeners: {},
    getAttribute(n) { return this.attrs[n] === undefined ? null : this.attrs[n]; },
    appendChild(c) { this.children.push(c); return c; },
    addEventListener(t, f) { this.listeners[t] = f; },
    remove() {}, click() {},
  };
  let inner = '';
  Object.defineProperty(el, 'innerHTML', {   // wie im Browser: Zuweisung ersetzt die Kinder
    get() { return inner; },
    set(v) { inner = v; this.children = []; },
  });
  return el;
}
for (const m of body.matchAll(/<([a-z0-9]+)((?:\s+[a-z0-9-]+(?:="[^"]*")?)*)\s*>/gi)) {
  const attrs = {};
  for (const a of m[2].matchAll(/([a-z0-9-]+)(?:="([^"]*)")?/gi)) attrs[a[1]] = a[2] === undefined ? '' : a[2];
  if (attrs.id || attrs['data-i18n'] || attrs['data-i18n-html']) {
    const el = makeEl(m[1], attrs);
    elements.push(el);
    if (attrs.id) byId[attrs.id] = el;
  }
}
// <title> liegt im <head>
const titleEl = makeEl('title', { 'data-i18n': 'docTitle' });
elements.push(titleEl);

const document = {
  documentElement: { lang: 'de' },
  body: makeEl('body', {}),
  getElementById(id) {
    if (id === 'pytlock-pins') return { textContent: block(/id="pytlock-pins">([\s\S]*?)<\/script>/) };
    if (id === 'pytlock-container') return { textContent: block(/id="pytlock-container">([\s\S]*?)<\/script>/) };
    return byId[id] || null;
  },
  querySelectorAll(sel) {
    const key = sel.replace(/[\[\]]/g, '');
    return elements.filter((e) => e.attrs[key] !== undefined);
  },
  createElement(tag) { return makeEl(tag, {}); },
  createTextNode(t) { return { textContent: t }; },
};
const errors = [];
const ctx = {
  atob, TextDecoder, TextEncoder, Uint8Array, DataView, Promise, console: { log() {}, error: (...a) => errors.push(a.join(' ')) },
  setTimeout, clearTimeout, setInterval: () => 1, clearInterval() {},
  fetch: () => Promise.reject(new Error('offline test')),
  document, navigator: { languages: [browserLang], language: browserLang },
  URL: { createObjectURL: () => 'blob:x', revokeObjectURL() {} }, Blob: function () {},
};
ctx.globalThis = ctx; ctx.window = ctx;
vm.createContext(ctx);
const inline = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);
vm.runInContext(inline[0], ctx, { filename: 'tlock-bundle.js' });
vm.runInContext(inline[1], ctx, { filename: 'sfx-core.js' });
ctx.pytlockSfx.connect = () => Promise.reject(new Error('offline test'));
try {
  vm.runInContext(inline[2], ctx, { filename: 'page.js' });
} catch (e) {
  errors.push(String(e && e.stack || e));
}
setTimeout(() => {
  const out = {
    lang: document.documentElement.lang,
    title: titleEl.textContent,
    h1: elements.find((e) => e.attrs['data-i18n'] === 'h1').textContent,
    status: byId['s-title'].children.map((c) => c.textContent || '').join('') || byId['s-title'].textContent,
    statusText: byId['s-text'].textContent,
    size: byId['f-size'].textContent,
    unlock: byId['f-unlock'].textContent,
    label: byId['f-label'].hidden ? null : byId['f-label'].textContent,
    relayBox: !byId['relay-box'].hidden,
    labelHead: byId['f-label-dt'].hidden ? null : byId['f-label-dt'].textContent,
    integrity: byId['f-integrity'].innerHTML,
    container: byId['b-container'].textContent,
    how1: elements.find((e) => e.attrs['data-i18n-html'] === 'how1').innerHTML,
    errors,
  };
  process.stdout.write(JSON.stringify(out) + '\n');
}, 50);
