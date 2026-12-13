/* pytlock – Logik der selbstentschlüsselnden HTML-Datei.
 *
 * Läuft im Browser (eingebettet in die HTML-Datei) und unter Node (Tests).
 * Erwartet die gebündelte tlock-js-Bibliothek als globales `tlockjs`.
 *
 * Sicherheitsrelevant:
 *  - Chain-Hash und öffentlicher Schlüssel des drand-Netzes sind fest
 *    vorgegeben (pins). drand-client prüft die Netzinformationen und die
 *    Signatur jeder Runde dagegen.
 *  - Die lokale Uhr wird nicht verwendet. Ob die Zielrunde erreicht ist, sagt
 *    allein das drand-Netz; vorher existiert der Schlüssel nicht.
 *  - Format 2: innen zusätzlich eine age-Kennwortdatei (scrypt), siehe
 *    ageScryptDecrypt; gleiche Bytes wie pytlock/agepw.py und age.
 */
(function (root) {
  'use strict';

  // ---------------------------------------------------------------- Sprache
  // Fehlermeldungen in Deutsch und Englisch; {0}, {1} werden ersetzt.
  var MSG = {
    de: {
      noLib: 'tlock-js fehlt',
      badHex: 'Ungültiger Hex-Wert',
      noZipDir: 'Kein ZIP-Verzeichnis gefunden',
      noZip64: 'ZIP64-Verzeichnis fehlt',
      badZip64: 'ZIP64-Verzeichnis defekt',
      badZipDir: 'ZIP-Verzeichnis defekt',
      compressed: 'Komprimierter ZIP-Eintrag wird nicht unterstützt: {0}',
      badEntry: 'ZIP-Eintrag defekt: {0}',
      incomplete: 'Container unvollständig, es fehlt: {0}',
      noMeta: 'Keine pytlock-Metadaten',
      version: 'Formatversion {0} wird nicht unterstützt',
      chain: 'Unbekanntes drand-Netzwerk (Chain-Hash weicht ab)',
      noNet: 'Keine Verbindung zum drand-Netz. {0}',
      hashPayload: 'SHA-256 des Chiffrats weicht von den Metadaten ab',
      hashPlain: 'SHA-256 des Klartexts weicht ab',
      commit: 'Commitment passt nicht zum Klartext',
      size: 'Größe des Klartexts weicht ab',
      needPw: 'Diese Datei ist zusätzlich mit einem Kennwort geschützt.',
      wrongPw: 'Das Kennwort ist falsch.',
      ageBad: 'Kennwortschicht beschädigt: {0}',
      fallbackName: 'entschluesselt.bin'
    },
    en: {
      noLib: 'tlock-js missing',
      badHex: 'Invalid hex value',
      noZipDir: 'No ZIP directory found',
      noZip64: 'ZIP64 directory missing',
      badZip64: 'ZIP64 directory damaged',
      badZipDir: 'ZIP directory damaged',
      compressed: 'Compressed ZIP entry not supported: {0}',
      badEntry: 'ZIP entry damaged: {0}',
      incomplete: 'Container incomplete, missing: {0}',
      noMeta: 'No pytlock metadata',
      version: 'Format version {0} is not supported',
      chain: 'Unknown drand network (chain hash differs)',
      noNet: 'No connection to the drand network. {0}',
      hashPayload: 'SHA-256 of the ciphertext differs from the metadata',
      hashPlain: 'SHA-256 of the plaintext differs',
      commit: 'Commitment does not match the plaintext',
      size: 'Plaintext size differs',
      needPw: 'This file is additionally protected with a password.',
      wrongPw: 'The password is wrong.',
      ageBad: 'Password layer damaged: {0}',
      fallbackName: 'decrypted.bin'
    }
  };
  var lang = 'de';

  // 'de', wenn die bevorzugte Browsersprache Deutsch ist, sonst 'en'.
  function detectLang(nav) {
    var list = (nav && (nav.languages && nav.languages.length ? nav.languages : [nav.language])) || [];
    var first = String(list[0] || '').toLowerCase();
    return first.indexOf('de') === 0 ? 'de' : 'en';
  }
  function setLang(l) { lang = MSG[l] ? l : 'en'; return lang; }
  function getLang() { return lang; }
  function t(key) {
    var s = (MSG[lang] && MSG[lang][key]) || MSG.en[key] || key;
    for (var i = 1; i < arguments.length; i++) s = s.replace('{' + (i - 1) + '}', arguments[i]);
    return s;
  }

  function lib() {
    if (!root.tlockjs) throw new Error(t('noLib'));
    return root.tlockjs;
  }

  // ---------------------------------------------------------------- Bytes

  function b64ToBytes(b64) {
    var clean = b64.replace(/[^A-Za-z0-9+/=]/g, '');
    var bin = atob(clean);
    var out = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  // tlock-js erwartet das Chiffrat als "binary"-String (ein Zeichen je Byte).
  function bytesToBinaryString(u8) {
    var parts = [];
    var CH = 0x8000;
    for (var i = 0; i < u8.length; i += CH) {
      parts.push(String.fromCharCode.apply(null, u8.subarray(i, i + CH)));
    }
    return parts.join('');
  }

  function hex(u8) {
    var s = '';
    for (var i = 0; i < u8.length; i++) s += (u8[i] < 16 ? '0' : '') + u8[i].toString(16);
    return s;
  }

  function hexToBytes(h) {
    if (!/^([0-9a-fA-F]{2})*$/.test(h)) throw new Error(t('badHex'));
    var out = new Uint8Array(h.length / 2);
    for (var i = 0; i < out.length; i++) out[i] = parseInt(h.substr(2 * i, 2), 16);
    return out;
  }

  function sha256hex(/* ...Uint8Array */) {
    var h = lib().sha256.create();
    for (var i = 0; i < arguments.length; i++) h.update(arguments[i]);
    return hex(h.digest());
  }

  function utf8(u8) {
    return new TextDecoder('utf-8').decode(u8);
  }

  // ---------------------------------------------------------------- ZIP
  // Minimaler Leser für den pytlock-Container: nur unkomprimierte Einträge
  // (STORED), ZIP64 wird unterstützt.

  function readZip(u8) {
    var dv = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
    var u16 = function (o) { return dv.getUint16(o, true); };
    var u32 = function (o) { return dv.getUint32(o, true); };
    var u64 = function (o) { return u32(o) + u32(o + 4) * 0x100000000; };

    var eocd = -1;
    for (var i = u8.length - 22; i >= Math.max(0, u8.length - 22 - 65535); i--) {
      if (u32(i) === 0x06054b50) { eocd = i; break; }
    }
    if (eocd < 0) throw new Error(t('noZipDir'));
    var count = u16(eocd + 10);
    var cdSize = u32(eocd + 12);
    var cdOff = u32(eocd + 16);
    if (count === 0xffff || cdOff === 0xffffffff || cdSize === 0xffffffff) {
      var loc = eocd - 20;
      if (loc < 0 || u32(loc) !== 0x07064b50) throw new Error(t('noZip64'));
      var z64 = u64(loc + 8);
      if (u32(z64) !== 0x06064b50) throw new Error(t('badZip64'));
      count = u64(z64 + 32);
      cdOff = u64(z64 + 48);
    }

    var entries = {};
    var p = cdOff;
    for (var n = 0; n < count; n++) {
      if (u32(p) !== 0x02014b50) throw new Error(t('badZipDir'));
      var method = u16(p + 10);
      var csize = u32(p + 20);
      var usize = u32(p + 24);
      var nameLen = u16(p + 28);
      var extraLen = u16(p + 30);
      var commentLen = u16(p + 32);
      var lho = u32(p + 42);
      var name = utf8(u8.subarray(p + 46, p + 46 + nameLen));
      var e = p + 46 + nameLen;
      var eEnd = e + extraLen;
      while (e + 4 <= eEnd) {
        var id = u16(e), len = u16(e + 2), q = e + 4;
        if (id === 0x0001) {
          if (usize === 0xffffffff) { usize = u64(q); q += 8; }
          if (csize === 0xffffffff) { csize = u64(q); q += 8; }
          if (lho === 0xffffffff) { lho = u64(q); q += 8; }
        }
        e += 4 + len;
      }
      if (method !== 0) throw new Error(t('compressed', name));
      if (u32(lho) !== 0x04034b50) throw new Error(t('badEntry', name));
      var start = lho + 30 + u16(lho + 26) + u16(lho + 28);
      entries[name] = u8.subarray(start, start + csize);
      p += 46 + nameLen + extraLen + commentLen;
    }
    return entries;
  }

  // ---------------------------------------------------------------- Container

  function openContainer(u8, pins) {
    var entries = readZip(u8);
    ['pytlock.json', 'payload.age', 'secret.age'].forEach(function (k) {
      if (!entries[k]) throw new Error(t('incomplete', k));
    });
    var meta = JSON.parse(utf8(entries['pytlock.json']));
    if (meta.format !== 'pytlock') throw new Error(t('noMeta'));
    var hasPw = !!(meta.password && typeof meta.password === 'object');
    if ((meta.version !== 1 && meta.version !== 2) || (meta.version === 2) !== hasPw ||
        (hasPw && meta.password.scheme !== 'age-scrypt')) {
      throw new Error(t('version', meta.version));
    }
    if (meta.drand.chain_hash !== pins.chainHash) {
      throw new Error(t('chain'));
    }
    var payloadOk = sha256hex(entries['payload.age']) === meta.payload.sha256;
    return { entries: entries, meta: meta, payloadOk: payloadOk };
  }

  // ---------------------------------------------------------------- Kennwort
  // age-Datei mit scrypt-Empfänger entschlüsseln (https://c2sp.org/age).

  var AGE_V1 = 'age-encryption.org/v1';
  var AGE_LABEL = 'age-encryption.org/v1/scrypt';
  var AGE_CHUNK = 64 * 1024 + 16;
  var AGE_MAX_LOG_N = 22;

  function codeError(code, message) {
    var e = new Error(message); e.code = code; return e;
  }
  function ageBad(why) { return codeError('ageBad', t('ageBad', why)); }

  function b64raw(s, size) {
    if (!/^[A-Za-z0-9+/]*$/.test(s) || s.length % 4 === 1) throw ageBad('base64');
    var out = b64ToBytes(s + '==='.slice(0, (4 - s.length % 4) % 4));
    if (out.length !== size) throw ageBad('base64');
    return out;
  }
  function concat(a, b) {
    var o = new Uint8Array(a.length + b.length); o.set(a, 0); o.set(b, a.length); return o;
  }
  function indexOf(u8, pat, from) {
    outer: for (var i = from || 0; i <= u8.length - pat.length; i++) {
      for (var j = 0; j < pat.length; j++) if (u8[i + j] !== pat[j]) continue outer;
      return i;
    }
    return -1;
  }
  function eq(a, b) {
    if (a.length !== b.length) return false;
    var d = 0;
    for (var i = 0; i < a.length; i++) d |= a[i] ^ b[i];
    return d === 0;
  }
  function chunkNonce(counter, last) {
    var n = new Uint8Array(12);
    for (var i = 10, c = counter; i >= 0 && c > 0; i--) { n[i] = c % 256; c = Math.floor(c / 256); }
    n[11] = last ? 1 : 0;
    return n;
  }

  // -> Promise<Uint8Array>; Fehler mit code 'wrongPassword' oder 'ageBad'
  function ageScryptDecrypt(u8, password) {
    var T = lib(), enc = new TextEncoder();
    return Promise.resolve().then(function () {
      var macAt = indexOf(u8, enc.encode('\n--- '), 0);
      if (macAt < 0 || macAt > 16384) throw ageBad('header');
      var nl = indexOf(u8, [10], macAt + 1);
      if (nl < 0) throw ageBad('header');
      var lines = utf8(u8.subarray(0, nl)).split('\n');
      if (lines[0] !== AGE_V1) throw ageBad('version');
      var a = (lines[1] || '').split(' ');
      if (a.length !== 4 || a[0] !== '->' || a[1] !== 'scrypt' || !/^[1-9][0-9]*$/.test(a[3])) {
        throw ageBad('stanza');
      }
      var logN = Number(a[3]);
      if (logN > AGE_MAX_LOG_N) throw ageBad('work factor');
      var body = '', i = 2;
      for (;;) {
        var line = lines[i];
        if (line === undefined || line.charAt(0) === '-') throw ageBad('header');
        body += line; i++;
        if (line.length < 64) break;
        if (line.length !== 64) throw ageBad('header');
      }
      if (i !== lines.length - 1 || lines[i].indexOf('--- ') !== 0) throw ageBad('stanza');
      var salt = b64raw(a[2], 16), wrapped = b64raw(body, 32), mac = b64raw(lines[i].slice(4), 32);
      var pw = enc.encode(String(password).normalize('NFC'));
      return T.scryptAsync(pw, concat(enc.encode(AGE_LABEL), salt),
                           { N: Math.pow(2, logN), r: 8, p: 1, dkLen: 32, maxmem: Math.pow(2, 31) })
        .then(function (wrapKey) {
          var fileKey = new T.ChaCha20Poly1305(wrapKey).open(new Uint8Array(12), wrapped);
          if (!fileKey) throw codeError('wrongPassword', t('wrongPw'));
          var hk = T.hkdf(T.sha256, fileKey, undefined, 'header', 32);
          if (!eq(T.hmac(T.sha256, hk, u8.subarray(0, macAt + 4)), mac)) throw ageBad('MAC');
          var nonce = u8.subarray(nl + 1, nl + 17);
          if (nonce.length !== 16) throw ageBad('nonce');
          var aead = new T.ChaCha20Poly1305(T.hkdf(T.sha256, fileKey, nonce, 'payload', 32));
          var rest = u8.subarray(nl + 17);
          if (!rest.length) throw ageBad('payload');
          var parts = [], total = 0, counter = 0;
          for (var pos = 0; pos < rest.length; pos += AGE_CHUNK) {
            var last = pos + AGE_CHUNK >= rest.length;
            var pt = aead.open(chunkNonce(counter, last), rest.subarray(pos, pos + AGE_CHUNK));
            if (!pt) throw ageBad('chunk ' + counter);
            if (last && !pt.length && counter > 0) throw ageBad('empty final chunk');
            parts.push(pt); total += pt.length; counter++;
          }
          var out = new Uint8Array(total), o = 0;
          parts.forEach(function (p) { out.set(p, o); o += p.length; });
          return out;
        });
    });
  }

  function needsPassword(opened) { return !!opened.meta.password; }
  function passwordHint(opened) {
    var h = opened.meta.password && opened.meta.password.hint;
    return typeof h === 'string' && h ? h : null;
  }

  // ---------------------------------------------------------------- drand

  function makeClient(relay, pins) {
    var T = lib();
    var opts = Object.assign({}, T.defaultChainOptions, {
      chainVerificationParams: { chainHash: pins.chainHash, publicKey: pins.publicKey }
    });
    var base = relay.replace(/\/+$/, '') + '/' + pins.chainHash;
    var chain = new T.HttpCachingChain(base, opts);
    // Leere HTTP-Optionen: kein eigener User-Agent-Header, damit der Browser
    // eine einfache CORS-Anfrage stellt.
    return new T.HttpChainClient(chain, opts, {});
  }

  // Alle Relays gleichzeitig fragen; das erste, das gültige Netzinformationen
  // liefert, gewinnt. Tote oder langsame Relays kosten so keine Wartezeit.
  function connect(pins) {
    var relays = (pins.relays || []).slice();
    return new Promise(function (resolve, reject) {
      var errors = [], left = relays.length, done = false;
      function fail(relay, e) {
        errors.push(relay + ': ' + (e && e.message ? e.message : e));
        if (--left === 0 && !done) reject(new Error(t('noNet', errors.join(' | '))));
      }
      if (!left) { reject(new Error(t('noNet', ''))); return; }
      relays.forEach(function (relay) {
        var c;
        try { c = makeClient(relay, pins); } catch (e) { fail(relay, e); return; }
        c.chain().info().then(function () {
          if (!done) { done = true; resolve(c); }
        }, function (e) { fail(relay, e); });
      });
    });
  }

  // Zustand laut drand-Netz; die Restzeit ergibt sich aus der Rundendifferenz.
  function status(client, meta) {
    return client.latest().then(function (b) {
      var target = Number(meta.drand.round);
      var remaining = Math.max(0, (target - b.round) * Number(meta.drand.period));
      return { latest: b.round, target: target, ready: b.round >= target, remaining: remaining };
    });
  }

  function u8of(b) { return new Uint8Array(b.buffer, b.byteOffset, b.byteLength); }

  function decrypt(client, opened, onPhase, password) {
    var T = lib();
    var phase = onPhase || function () {};
    var meta = opened.meta;
    var pw = needsPassword(opened);
    var secret, plain;
    if (pw && !password) return Promise.reject(codeError('needPassword', t('needPw')));
    phase('secret');
    return T.timelockDecrypt(bytesToBinaryString(opened.entries['secret.age']), client)
      .then(function (s) {
        if (!pw) return u8of(s);
        phase('password');
        return ageScryptDecrypt(u8of(s), password);
      })
      .then(function (s) {
        secret = JSON.parse(utf8(s));
        phase('payload');
        return T.timelockDecrypt(bytesToBinaryString(opened.entries['payload.age']), client);
      })
      .then(function (pt) {
        return pw ? ageScryptDecrypt(u8of(pt), password) : u8of(pt);
      })
      .then(function (p) {
        plain = p;
        phase('verify');
        if (!opened.payloadOk) throw new Error(t('hashPayload'));
        if (sha256hex(plain) !== secret.sha256) throw new Error(t('hashPlain'));
        if (sha256hex(hexToBytes(secret.salt), plain) !== meta.commitment.sha256) {
          throw new Error(t('commit'));
        }
        if (typeof secret.size === 'number' && secret.size !== plain.length) {
          throw new Error(t('size'));
        }
        return { filename: safeFilename(secret.filename), bytes: plain, sha256: secret.sha256 };
      });
  }

  function safeFilename(name) {
    name = String(name || '').replace(/\\/g, '/').split('/').pop();
    name = name.replace(/[\x00-\x1f<>:"|?*]/g, '_').replace(/^[ .]+|[ .]+$/g, '');
    return name || t('fallbackName');
  }

  function isTooEarly(err) {
    var m = String(err && err.message || err);
    return /too early|not yet|404/i.test(m);
  }

  root.pytlockSfx = {
    b64ToBytes: b64ToBytes, readZip: readZip, openContainer: openContainer,
    makeClient: makeClient, connect: connect, status: status, decrypt: decrypt,
    safeFilename: safeFilename, isTooEarly: isTooEarly, sha256hex: sha256hex, hex: hex,
    ageScryptDecrypt: ageScryptDecrypt, needsPassword: needsPassword, passwordHint: passwordHint,
    detectLang: detectLang, setLang: setLang, getLang: getLang, t: t
  };
})(typeof window !== 'undefined' ? window : globalThis);
