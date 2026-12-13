# pytlock-Containerformat, Version 1 und 2

Version 2 (ab pytlock 0.7.0) unterscheidet sich nur durch eine zusätzliche
Kennwortschicht, siehe [Kennwort (Version 2)](#kennwort-version-2). Container
ohne Kennwort bleiben Version 1.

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
- `label` (optional, ab 0.5.0): öffentliche Bezeichnung, z. B. „Aufgabe 3“, höchstens
  200 Zeichen. Sie steht **unverschlüsselt** in den Metadaten und ist schon vor dem
  Freigabezeitpunkt für jeden lesbar. Anzeigeprogramme behandeln sie als reinen Text.
  Leser ohne Kenntnis des Feldes ignorieren es; die Formatversion bleibt 1.
- `password` (nur Version 2): `{"scheme": "age-scrypt", "hint": "fi-2026"}`.
  `hint` ist optional, öffentlich und vor der Freigabe lesbar; er sagt nur,
  welches Kennwort gemeint ist. Das Kennwort selbst steht nirgends.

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

## Kennwort (Version 2)

Mit Kennwort liegen in `payload.age` und `secret.age` zwei Schichten, beide
Standardformate:

```
tlock-Chiffrat (außen, drand-Runde)
  └─ age-Datei mit scrypt-Empfänger (innen, Kennwort)
       └─ Klartext bzw. secret-JSON
```

- Innere Schicht nach [age v1](https://c2sp.org/age), einziger Empfänger
  `scrypt`, Aufwand `log2 N = 18` (age-Standard, r = 8, p = 1). Das Kennwort
  wird vor der Verwendung in Unicode-NFC gebracht.
- Beide Teile tragen die Schicht: Ohne Kennwort sind nach der Freigabe weder
  Inhalt noch Originalname, Größe oder Commitment-Salt lesbar.
- Zeitstempel und Hashes sind unverändert definiert: `payload.sha256` und
  `payload.tsr` beziehen sich auf das äußere Chiffrat, `commitment.tsr` auf
  `SHA-256(salt ‖ Klartext)`.
- Eine Datei hat genau ein Kennwort (age erlaubt bei scrypt nur einen
  Empfänger).
- Ältere pytlock-Versionen lehnen Version 2 mit „Formatversion 2 wird nicht
  unterstützt“ ab, statt die innere Schicht als Klartext auszugeben.

Ohne pytlock: `tle -d payload.age | age -d -o klartext` (age fragt nach dem
Kennwort), entsprechend `tle -d secret.age | age -d`.

## Externe Prüfung

```sh
unzip datei.pytlock -d x && cd x

# 1. Entschlüsseln (ab Zielrunde)
tle -d -o klartext payload.age
#    Version 2 (mit Kennwort): tle -d payload.age | age -d -o klartext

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
| `<script type="application/json" id="pytlock-pins">` | `chainHash`, `publicKey`, `relays` des drand-Netzes (eigene aus den Einstellungen, dann alle öffentlichen; die Seite fragt sie gleichzeitig) |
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

## Seriendatei (`.pytlock-serie`, ab 0.5.0)

Eine Serie verschlüsselt mehrere Dateien auf regelmäßige Termine. Die Seriendatei ist
UTF-8-JSON und enthält **keine Geheimnisse** – nur Plan und Zuordnung. Pfade sind
relativ zur Seriendatei (mit `/`), damit man den ganzen Ordner verschieben kann.

```json
{
  "format": "pytlock-serie",
  "version": 1,
  "rule":  { "start": "2027-01-12T08:00", "repeat": "weekly", "every": 1 },
  "items": [
    { "source": "q/a.txt", "label": "Aufgabe 1", "pinned": "2027-01-13T10:00" }
  ],
  "output": { "dir": "gesperrt", "format": "pytlock" },
  "results": [
    { "source": "q/a.txt", "outputs": ["kurs-c-01-20270113.pytlock"],
      "time_utc": "2027-01-13T09:00:00Z", "round": 35000000,
      "payload_sha256": "<hex>", "created_utc": "2026-12-12T14:00:00Z" }
  ]
}
```

- `rule.start`, `pinned`: Ortszeit ohne Zeitzone (Wanduhrzeit). Eine wöchentliche
  Serie um 8:00 bleibt auch über die Zeitumstellung um 8:00.
- `rule.repeat`: `daily`, `workdays` (Mo–Fr, ohne Feiertage), `weekly`, `monthly`,
  `once` (ab 0.5.3: alle Dateien zum Starttermin; `every` wird ignoriert –
  pytlock 0.5.0–0.5.2 lehnt solche Seriendateien mit klarer Meldung ab);
  `every`: jeder n-te Termin. Monatlich am 31. wird in kürzeren Monaten zum letzten
  Tag, danach wieder der 31.
- `items`: Reihenfolge = Nr. in der Serie. `pinned` legt einen Termin fest und
  belegt den Regeltermin dieser Nummer (die übrigen verschieben sich nicht).
- `naming` (optional, ab 0.6.0): `{"prefix": "fi-2026", "start": 14}`. Mit
  Kennzeichen heißen die Ausgaben `<prefix>-<Nr>-<JJJJMMTT>`, Nummern ab
  `start` (beim Anlegen die nächste freie im Ausgabeordner, danach fest).
  Einzeldateien mit demselben Kennzeichen setzen die Nummerierung fort.
- `password` (optional, ab 0.7.0): `{"hint": "fi-2026"}` – die Serie wird mit
  Kennwort verschlüsselt. Gespeichert werden nur der Schutz und der öffentliche
  Hinweis, nie das Kennwort; es wird bei jedem Lauf neu abgefragt.
- `output.label_in_name` (optional, ab 0.7.2): `true` hängt die Bezeichnung jeder
  Zeile an den Ausgabenamen an: `<prefix>-<Nr>-<JJJJMMTT>-<bezeichnung>` (ASCII,
  klein, Umlaute als ae/oe/ue/ss, höchstens 40 Zeichen).
- `output.dir` (optional, sonst Ordner der Seriendatei), `output.format`:
  `pytlock`, `html` oder `both`.
- Serienname: der Dateiname der Seriendatei ohne Endung (ab 0.7.0; kein eigenes
  Feld mehr). Er erscheint in Kalender und Serienliste.
- Ausgabenamen ohne Kennzeichen: `<Serienname als slug>-<Nr.>-<JJJJMMTT>.pytlock`
  (bzw. `.tlock.html`); die Nummer hat so viele Stellen, wie die Serie braucht.
- `results`: nach jedem fertigen Eintrag geschrieben. Damit lässt sich jede
  Ausgabedatei ihrer Quelle zuordnen (auch per `payload_sha256` gegen
  `pytlock.json`), und ein abgebrochener Lauf setzt beim nächsten Eintrag fort.

## Versionierung und Kompatibilität

- Die Formatversion steht in `pytlock.json` (`"version"`) und in `LIESMICH.txt`.
- **pytlock liest alle jemals veröffentlichten Formatversionen.** Neue
  Versionen kommen hinzu, alte werden nie entfernt.
- pytlock schreibt die niedrigste Version, die für die gewählten Optionen
  genügt: ohne Kennwort Version 1, mit Kennwort Version 2. So bleiben Dateien
  ohne Kennwort auch für ältere pytlock-Versionen lesbar.
- Neue, optionale Felder ohne geänderte Bedeutung dürfen ohne neue Version
  hinzukommen (Beispiele: `label`, `password.hint`); Leser ignorieren
  unbekannte Felder. Wer Felder entfernt oder ihre Bedeutung ändert, muss die
  Version erhöhen.
- Leser lehnen unbekannte Versionen mit einer klaren Meldung ab, statt zu raten.
- Abgesichert durch eingefrorene Referenz-Container in `tests/fixtures/golden`
  (Version 1 als Datei und Ordner, Version 2 mit Kennwort, jeweils auch als
  HTML), erzeugt mit pytlock 0.7.0. Jede Version muss sie in der CI prüfen und
  entschlüsseln können (`tests/test_golden.py`); sie werden nie neu erzeugt.

Grenze, die kein Format lösen kann: Der Schlüssel entsteht erst mit der
Signatur der Zielrunde von drand quicknet. Stellt die League of Entropy das
Netz vor dem Zielzeitpunkt ein, bleibt die Datei dauerhaft verschlossen. Für
Sperrzeiten von Tagen bis Monaten ist das unerheblich; für viele Jahre ist es
ein echtes Risiko.
