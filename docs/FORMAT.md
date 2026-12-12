# pytlock-Containerformat, Version 1

Eine `.pytlock`-Datei ist ein gewöhnliches ZIP-Archiv (alle Einträge
unkomprimiert, ZIP64 erlaubt). Sie lässt sich mit jedem Entpacker öffnen. Alle
Bestandteile sind mit Standardwerkzeugen prüfbar, pytlock selbst wird dafür
nicht gebraucht.

| Eintrag          | Inhalt |
|------------------|--------|
| `pytlock.json`   | öffentliche Metadaten (UTF-8-JSON, siehe unten) |
| `payload.age`    | tlock-Chiffrat der Datei im age-Format, erzeugt mit `tle -e -r <runde>` |
| `secret.age`     | tlock-Chiffrat (gleiche Runde) eines JSON-Objekts mit Salt, Originaldateiname, Größe und SHA-256 des Klartexts |
| `payload.tsr`    | RFC-3161-`TimeStampResp` über `SHA-256(payload.age)` |
| `commitment.tsr` | RFC-3161-`TimeStampResp` über `SHA-256(salt ‖ Klartext)` |
| `LIESMICH.txt`   | Kurzanleitung zur externen Prüfung, ab 0.4.0 auf Deutsch und Englisch |

## pytlock.json

```json
{
  "format": "pytlock",
  "version": 1,
  "created_by": "pytlock 0.1.0",
  "tle_version": "v1.2.0",
  "target_time_utc": "2027-01-01T11:00:00Z",
  "drand": {
    "beacon_id": "quicknet",
    "chain_hash": "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971",
    "scheme": "bls-unchained-g1-rfc9380",
    "genesis_time": 1692803367,
    "period": 3,
    "round": 35332612,
    "round_time_utc": "2027-01-01T11:00:00Z",
    "relay": "https://api.drand.sh/"
  },
  "payload":    { "file": "payload.age", "size": 1234, "sha256": "<hex>" },
  "secret":     { "file": "secret.age" },
  "commitment": { "algorithm": "sha256(salt || plaintext)", "sha256": "<hex>" },
  "timestamps": [
    { "covers": "payload",    "file": "payload.tsr",    "tsa_name": "FreeTSA",
      "tsa_url": "https://freetsa.org/tsr", "gen_time_utc": "…", "serial": "…", "tsa_subject": "…" },
    { "covers": "commitment", "file": "commitment.tsr", "…": "…" }
  ]
}
```

(Werte beispielhaft.)

- `target_time_utc`: vom Nutzer gewählter Zeitpunkt.
- `drand.round`: erste quicknet-Runde, die zu diesem Zeitpunkt oder danach veröffentlicht wird.
  Es gilt `round_time = genesis_time + (round − 1) · period`.
- `gen_time_utc` dient nur der Bequemlichkeit. Maßgeblich ist das `genTime` im signierten Token.

## secret.age (Klartext nach Entschlüsselung)

```json
{ "version": 1, "salt": "<64 hex>", "filename": "brief.txt", "size": 1234, "sha256": "<hex>" }
```

Bei einem verschlüsselten **Ordner** (ab pytlock 0.3.0) kommen zwei Felder hinzu:

```json
{ "version": 1, "salt": "…", "filename": "Aufgaben.zip", "size": 52311, "sha256": "…",
  "kind": "folder", "folder": "Aufgaben" }
```

- `kind`: `"folder"`; fehlt das Feld, ist der Inhalt eine einzelne Datei.
- `folder`: Name des Ordners (NFC).
- `filename`, `size` und `sha256` beziehen sich auf das ZIP, also genau auf
  den Klartext in `payload.age`.

## Ordner als Inhalt

Der Klartext ist dann ein ZIP mit diesen Eigenschaften:

- alle Einträge unkomprimiert (`STORED`), ZIP64, Datendeskriptoren (das
  Archiv wird als Datenstrom erzeugt)
- Namen in UTF-8 (Flag 0x800), Unicode-NFC, `/` als Trenner, der
  Ordnername als oberste Ebene (`Aufgaben/…`), leere Ordner als eigene
  Einträge
- Unix-Rechte in `external_attr` (nur das Ausführbar-Bit ist von Bedeutung),
  Änderungszeit zusätzlich als UTC im Extra-Feld 0x5455
- nicht enthalten: Symlinks/Junctions, Sonderdateien und Systemdateien wie
  `.DS_Store`, `._*`, `Thumbs.db`, `desktop.ini`, `__MACOSX/`

`tle -d` und pytlock vor 0.3.0 liefern dieses ZIP unverändert als
`Aufgaben.zip`; es lässt sich mit jedem Entpacker öffnen. Die Formatversion
bleibt deshalb 1.

pytlock packt das ZIP nach der Hash-Prüfung in einen neuen Ordner aus und
passt Namen an das Zielsystem an:

| Fall | Behandlung |
|---|---|
| unter Windows unzulässige Zeichen `< > : " \ \| ? *` | durch `_` ersetzt (nur unter Windows) |
| reservierte Namen `CON`, `PRN`, `AUX`, `NUL`, `COM1`–`9`, `LPT1`–`9` (auch mit Endung) | `_` vorangestellt (nur unter Windows) |
| Punkt oder Leerzeichen am Namensende | durch `_` ersetzt (nur unter Windows) |
| Steuerzeichen | überall durch `_` ersetzt |
| Name über 255 Zeichen (Windows) bzw. 255 Bytes | gekürzt, Endung bleibt |
| Namen, die sich nur in Groß-/Kleinschreibung oder Unicode-Form unterscheiden | zweiter Name bekommt ` (2)` usw. |
| Pfad mit `..`, absolute Pfade | Eintrag wird nicht ausgepackt |
| Symlink-Einträge | werden nicht angelegt |
| Pfade über 260 Zeichen unter Windows | werden über das Präfix `\\?\` geschrieben |

Jede Umbenennung und jeder übersprungene Eintrag wird angezeigt. Ein schon
vorhandener Ordner gleichen Namens wird nie überschrieben, das Ergebnis heißt
dann `Aufgaben (2)`. Schlägt das Auspacken fehl (z. B. Platte voll), bleibt
das geprüfte ZIP als `Aufgaben.zip` im Zielordner liegen.

## Warum Salt und Commitment?

Ein offener `SHA-256(Klartext)` würde das Zeitschloss bei kurzen oder
erratbaren Inhalten aushebeln: Wer den Container hat, könnte Kandidaten wie
„ja“, „nein“ oder eine Zahl hashen und vergleichen. Deshalb wird nur
`SHA-256(salt ‖ Klartext)` gestempelt und offen gespeichert. Das 32-Byte-Salt
liegt zeitgesperrt in `secret.age`. Aus demselben Grund steht auch der
Originaldateiname nur dort.

Offen bleiben weiterhin die **Größe** (das Chiffrat ist nur wenige hundert
Bytes größer als der Klartext) und der **Zielzeitpunkt**.

## Externe Prüfung

```sh
unzip datei.pytlock -d x && cd x

# 1. Entschlüsseln (ab Zielrunde)
tle -d -o klartext payload.age

# 2. Einlieferungszeit lesen und Stempel über das Chiffrat prüfen
openssl ts -reply -in payload.tsr -text
openssl ts -verify -in payload.tsr -data payload.age -CAfile <TSA-Wurzel.pem>

# 3. Stempel über den Klartext prüfen
tle -d secret.age                                    # zeigt "salt"
(printf '%s' <salt-hex> | xxd -r -p; cat klartext) > commit.bin
openssl ts -verify -in commitment.tsr -data commit.bin -CAfile <TSA-Wurzel.pem>
```

TSA-Wurzeln: FreeTSA `https://freetsa.org/files/cacert.pem`, DigiCert
„DigiCert Trusted Root G4“ (im System- bzw. Mozilla-Zertifikatsspeicher).

## Selbstentschlüsselnde HTML-Datei (`.tlock.html`)

Eine HTML-Datei, die den Container unverändert enthält. Erkennungsmerkmal in
den ersten 4 KB: `<meta name="generator" content="pytlock-sfx">`.

| Bestandteil | Inhalt |
|---|---|
| `<script type="application/octet-stream" id="pytlock-container">` | der komplette `.pytlock`-Container, Base64 mit Zeilenumbrüchen |
| `<script type="application/json" id="pytlock-pins">` | `chainHash`, `publicKey`, `relays` des drand-Netzes |
| erstes Inline-Skript | tlock-js (gebündelt, SHA-256 in `src/pytlock/data/sfx/BUNDLE.txt`) |
| zweites Inline-Skript | `sfx-core.js`: ZIP-Leser, drand-Abfrage, Entschlüsselung, Prüfungen |
| drittes Inline-Skript | Oberfläche |

Die Seite akzeptiert nur Container, deren `drand.chain_hash` den Pins
entspricht. drand-client prüft Netzinformationen und Runden-Signaturen gegen
den gepinnten Schlüssel. Nach dem Entschlüsseln prüft die Seite wie pytlock
SHA-256 des Chiffrats, SHA-256 des Klartexts, das Commitment und die Größe.
Die RFC-3161-Zeitstempel zeigt sie nur an; vollständig geprüft werden sie mit
pytlock oder `openssl` (Container über die Seite speichern oder
`pytlock info datei.tlock.html`).

Den Container ohne Browser herausholen: Inhalt zwischen
`id="pytlock-container">` und dem folgenden `</script>` Base64-dekodieren.

## Versionierung

Leser lehnen unbekannte `version`-Werte ab. Neue Felder ohne geänderte Semantik
dürfen hinzukommen. Wer Felder entfernt oder ihre Bedeutung ändert, muss die
Version erhöhen.
