# pytlock

*English version: [README.en.md](README.en.md)*

Zeitschloss für Dateien: pytlock verschlüsselt eine Datei oder einen ganzen
Ordner so, dass sie erst ab einem gewählten Zeitpunkt wieder entschlüsselt
werden können. Die Einlieferungszeit
wird über RFC-3161-Zeitstempel belegt.

- **Zeitschloss ohne lokalen Schlüssel:** [drand/tlock](https://github.com/drand/tlock)
  über das quicknet-Netz der League of Entropy. Den Entschlüsselungsschlüssel
  gibt es vor dem Zielzeitpunkt nirgends. Die Systemuhr spielt keine Rolle.
- **Offenes Format:** Die `.pytlock`-Datei ist ein ZIP. Der Inhalt lässt sich
  auch ohne pytlock mit `tle` entschlüsseln, die Zeitstempel lassen sich mit
  `openssl ts -verify` prüfen ([docs/FORMAT.md](docs/FORMAT.md)).
- **Datensparsam:** Ver- und Entschlüsselung laufen auf dem eigenen Rechner
  bzw. im Browser. Ins Netz gehen nur Rundennummern (drand) und zwei Hashwerte
  (Zeitstempeldienst) – nie Inhalt, Dateiname oder Kennwort. Kein Server, kein
  Konto, kein Betreiber.
- **Ordner:** Ein Ordner wird mit allen Unterordnern als ein Container
  verschlüsselt. Beim Entschlüsseln entsteht er neu; Namen, die auf dem
  jeweiligen System nicht erlaubt sind (z. B. `:` oder `CON` unter Windows),
  werden angepasst und angezeigt. Verschlüsseln auf dem Mac und entschlüsseln
  unter Windows (oder umgekehrt) funktioniert. Beim Entschlüsseln wird kurzzeitig
  der doppelte Platz gebraucht (erst das ZIP, dann der ausgepackte Ordner). Details:
  [docs/FORMAT.md](docs/FORMAT.md#ordner-als-inhalt).
- **Deutsch und Englisch:** Oberfläche, Kommandozeile, Fehlermeldungen und die
  selbstentschlüsselnde Seite. pytlock startet in der Systemsprache (Deutsch,
  sonst Englisch); umschalten über das Menü „Sprache / Language“, auf der
  Kommandozeile mit `--lang de|en`. Die selbstentschlüsselnde Seite richtet
  sich nach der Browsersprache des Empfängers.
- **Kennzeichen (ab 0.6.0):** optional, z. B. `fi-2026`. Dann heißen
  Einzeldateien und Serien einheitlich `<kennzeichen>-<nr>-<datum>`, die Nummer
  läuft je Kennzeichen und Ordner durch (Serie 01–12, danach Einzeldatei 13 …).
  So bleibt eine gemischte Sammlung in einem Repository übersichtlich. CLI:
  `--prefix`, bei Serien zusätzlich `--start-number`. Auf Wunsch kommt die
  Bezeichnung mit in den Namen (`…-<datum>-aufgabe-3.pytlock`, ab 0.7.2,
  CLI `--label-in-name`).
- **Kennwort als zweites Schloss (ab 0.7.0):** optional. Nach der Freigabe
  braucht man dann zusätzlich das Kennwort – etwa ein Kennwort je Jahrgang,
  wenn alle Lösungen in einem gemeinsamen Repository liegen. Innen age
  (scrypt), außen tlock; ohne pytlock mit `tle -d … | age -d` zu öffnen. Ein
  öffentlicher Hinweis (vorbelegt mit dem Kennzeichen) sagt, welches Kennwort
  gemeint ist. pytlock speichert das Kennwort nirgends; im Beleg nur auf Wunsch
  (dann „STRENG VERTRAULICH“). Die HTML-Seite fragt nach der Freigabe danach.
  CLI: `--password` (verdeckte Abfrage) oder `--password-file`,
  `--password-hint`.
- **Einlieferungsbeleg (PDF, ab 0.5.7):** Nach dem Verschlüsseln hält „Beleg
  (PDF) …“ fest, welche Originaldatei in welchem Container steckt – mit
  Prüfsummen, Freigabe und Zeitstempeln. Nur für den Ersteller, nicht mit den
  Dateien weitergeben.
- **Einlieferungsnachweis:** DigiCert, ersatzweise FreeTSA (ab 0.5.5; vorher
  umgekehrt). Fällt eine TSA aus, wechselt pytlock sofort und lässt sie für
  15 Minuten aus. Gestempelt werden
  das Chiffrat und ein gesalzenes Klartext-Commitment.
- **Selbstentschlüsselnd (optional):** Mit „Selbstentschlüsselnde Datei
  (.tlock.html)“ (CLI: `--format html`, kurz `--html`) entsteht eine `.tlock.html`-Datei,
  wahlweise statt der `.pytlock`-Datei oder zusätzlich aus demselben Container
  (beide Kästchen ankreuzen, CLI: `--format both`).
  Der Empfänger öffnet sie in einem beliebigen Browser und entschlüsselt sie ab
  dem Zielzeitpunkt ohne pytlock. In der Oberfläche sind beide Formate
  vorgewählt (ab 0.5.6). Die Seite kennt alle öffentlichen drand-Relays und
  fragt sie gleichzeitig. Bis 20 MB, weil der Browser die Datei
  vollständig im Speicher hält; für `.pytlock`-Dateien gibt es keine Grenze.

- **Neue Serie (ab 0.7.3):** leert Liste und Ausgabeordner, behält Kennzeichen
  und Kennwort – für jahrgangsweises Arbeiten.
- **Kennwort an Kennzeichen gebunden, Ablageordner (ab 0.8.0):** siehe
  [Einstellungen](#einstellungen).
- **Bezeichnung aus Dateinamen (ab 0.7.4):** Kästchen „aus Dateinamen“ bzw.
  Vorlage `{name}` (kombinierbar: `Aufgabe {n}: {name}`). Die Bezeichnung ist
  öffentlich – der Originalname ist dann vor der Freigabe sichtbar.
- **Serien (Reiter „Serie“ ab 0.5.2, Kommandozeile ab 0.5.0):** mehrere Dateien auf regelmäßige Termine
  (täglich, werktags, wöchentlich, monatlich, jeder n-te) oder alle zu einem
  gemeinsamen Termin („einmalig“), einzelne Termine
  festlegbar. Die Seriendatei `.pytlock-serie` hält Plan und Zuordnung
  Quelle → Ausgabe; Ausgabenamen enthalten Nummer und Datum. Eine optionale
  öffentliche Bezeichnung („Aufgabe 3“) ist schon vor der Freigabe sichtbar.
  In der Oberfläche: Dateien in die Liste ziehen, Regel wählen, die Vorschau
  zeigt Termine und Ausgabenamen (gleiche Termine farbig), Fortschritt je Zeile;
  eine vorhandene Serie lässt sich öffnen und weiterführen. Einzelne Termine per
  Doppelklick festlegen; die Freigabetermine als Kalender (`.ics`) exportieren
  (Titel nur mit Serienname und Bezeichnung, nie mit dem Originalnamen; CLI:
  `pytlock series ics`). „Liste (PDF) …“ druckt die Zuordnung Original →
  Ausgabe. Format: [docs/FORMAT.md](docs/FORMAT.md#seriendatei-pytlock-serie-ab-050).

Hintergrund, Entscheidungen und Bedrohungsmodell: [docs/DESIGN.md](docs/DESIGN.md).

## Installation (Release)

Unter [Releases](../../releases):

- `pytlock-windows-x64-setup.exe` – Windows 10/11, Installer (ohne Adminrechte
  installierbar, Startmenü-Eintrag, Deinstallation über „Apps“)
- `pytlock-windows-x64-portable.zip` – Windows 10/11, ohne Installation
- `pytlock-macos-arm64.dmg` – macOS mit Apple Silicon
- `pytlock_<version>_amd64.deb` – Debian 12/13, Ubuntu 22.04/24.04 (x86_64):
  `sudo apt install ./pytlock_<version>_amd64.deb`

Die Kommandozeile steckt in allen Paketen (ab 0.5.1):
- **Linux:** `pytlock` ohne Argumente startet die Oberfläche, mit Argumenten die
  Kommandozeile.
- **Windows:** `pytlock-cli.exe` im Programmordner
  (`%LOCALAPPDATA%\Programs\pytlock\`).
- **macOS:** `/Applications/pytlock.app/Contents/MacOS/pytlock` mit Argumenten.
  Für einen kurzen Befehl `pytlock` siehe
  [packaging/LIESMICH-macOS.txt](packaging/LIESMICH-macOS.txt) (vier Zeilen, ohne sudo).

Die Programme sind **nicht signiert**.
- macOS: Per Browser geladene, nicht notarisierte Apps startet macOS 27 nicht
  (Herkunftsmarkierung `com.apple.provenance`). Download daher per curl, siehe
  [packaging/LIESMICH-macOS.txt](packaging/LIESMICH-macOS.txt).
- Windows: SmartScreen zeigt eine Warnung. Weiter über „Weitere Informationen“
  → „Trotzdem ausführen“.

Verschlüsseln und Entschlüsseln brauchen eine Internetverbindung.

## Entwicklung

Python 3.12, PyCharm.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

`tle` (Go-Referenzimplementierung) nach `vendor/tle/` holen. Weder Go noch
Adminrechte sind nötig. Das offizielle Release v1.2.0 gegen `checksums.txt`
prüfen:

```sh
mkdir -p vendor/tle && cd vendor/tle
B=https://github.com/drand/tlock/releases/download/v1.2.0
curl -LO $B/checksums.txt -LO $B/tlock_1.2.0_darwin_arm64.tar.gz
grep darwin_arm64 checksums.txt | shasum -a 256 -c
tar -xzf tlock_1.2.0_darwin_arm64.tar.gz tle LICENSE-MIT LICENSE-APACHE
cd ../..
vendor/tle/tle -m
```

Alternativ mit Go: `GOBIN="$PWD/vendor/tle" go install github.com/drand/tlock/cmd/tle@v1.2.0`

Tests und Start:

```sh
pytest
pytest -m live
python -m pytlock
pytlock encrypt brief.txt --at 2027-01-01T12:00
pytlock encrypt Loesungen/ --at 7d --html    # ganzer Ordner, selbstentschlüsselnd
pytlock encrypt brief.txt --at 30d --format both   # .pytlock und .tlock.html
pytlock encrypt loesung3.pdf --at 7d --label "Aufgabe 3"   # öffentliche Bezeichnung

# Serie: jede Woche dienstags 8:00 eine Lösung freigeben
pytlock series init "Kurs C.pytlock-serie" loesungen/*.pdf --start 2027-01-12T08:00 \
        --repeat weekly --label "Aufgabe {n}" --format both
pytlock series show "Kurs C.pytlock-serie"    # Plan und Prüfung
pytlock series ics  "Kurs C.pytlock-serie"    # Termine als Kalender (Kurs C.ics)
pytlock series run  "Kurs C.pytlock-serie"    # verschlüsseln (setzt nach Abbruch fort)
pytlock info pytlock-20270101-1100Z.pytlock
pytlock decrypt pytlock-20270101-1100Z.pytlock
```

Der Name einer `.pytlock`-Datei ist frei wählbar und darf geändert werden; der
Originalname steckt verschlüsselt im Container. Eine vorhandene Ausgabedatei
wird nie still überschrieben (GUI: Rückfrage, CLI: nur mit `--overwrite`).

`pytest` läuft ohne Netz (mit Fake-tle und Test-TSA), `pytest -m live` gegen das
echte drand-Netz, echte TSAs und das echte tle.

`tle` wird in dieser Reihenfolge gesucht: `PYTLOCK_TLE`, App-Bundle,
`vendor/tle/`, `PATH`.

Texte: alle Texte stehen in `src/pytlock/strings_de.py` und `strings_en.py`
(gleiche Namen und Platzhalter, geprüft von `tests/test_i18n.py`). Die
selbstentschlüsselnde Seite hat eigene Wörterbücher (`UI` in
`data/sfx/template.html`, `MSG` in `sfx-core.js`).

FreeTSA-Wurzelzertifikat einmalig holen, Fingerabdruck mit freetsa.org
vergleichen und committen:

```sh
python scripts/fetch_tsa_certs.py
```

Ohne diese Datei lässt sich die Kette von FreeTSA nicht prüfen. DigiCert, die
erste Standard-TSA, braucht sie nicht: Ihre Wurzel ist im certifi-Bundle enthalten.

## Release

```sh
git tag v0.1.0 && git push origin v0.1.0
```

GitHub Actions baut `tle` aus den Quellen, führt Unit- und Live-Tests aus,
paketiert mit PyInstaller für macOS arm64 (DMG), Windows x64 (Inno-Setup-Installer
und portables ZIP) und Linux x86_64 (.deb, gebaut auf Ubuntu 22.04) und
veröffentlicht ein Release mit `SHA256SUMS.txt`. Der Tag muss zu `__version__`
in `src/pytlock/__init__.py` passen, sonst bricht der Build ab.

Die Qt-Version steht fest in `packaging/constraints.txt`. Vor dem ersten Release
mit einer neuen Qt-Version einmal Actions → „Qt-Quellcode bereitstellen“ mit
dieser Version starten (legt das Release `qt-src-<Version>` an); sonst bricht
der Release-Lauf ab.

## Einstellungen

Optional in `~/.pytlock.json`:

```json
{
  "relays": ["https://api.drand.sh/", "https://drand.cloudflare.com/"],
  "tsas": [
    {"name": "DigiCert", "url": "http://timestamp.digicert.com"},
    {"name": "FreeTSA", "url": "https://freetsa.org/tsr"}
  ],
  "language": "de"
}
```

`language` (`de` oder `en`) schreibt die Oberfläche beim Umschalten selbst; die
übrigen Einträge bleiben erhalten.

Ab 0.8.0 gibt es dafür auch einen Dialog (Datei → Einstellungen …, macOS im
Programm-Menü):
- **Ablageordner** für Belege, Listen, Seriendateien und Kalender, wahlweise je
  Kennzeichen; Seriendateien werden dort nummeriert (`fi-2026-serie-01…`).
  pytlock warnt, wenn solche Unterlagen neben Container, Quellen oder in ein
  Git-Repository sollen.
- **Kennwort an Kennzeichen binden:** pytlock merkt sich je Kennzeichen Hinweis
  und einen Prüfwert (nie das Kennwort) und weist ein anderes Kennwort für
  dasselbe Kennzeichen ab. Global und je Kennzeichen abschaltbar; CLI
  `--no-password-check`. Vorrang hat die Umgebungsvariable
`PYTLOCK_LANG`, ohne beides gilt die Systemsprache.

## Zitieren

Metadaten zum Zitieren stehen in [CITATION.cff](CITATION.cff) (GitHub: „Cite
this repository“). Releases werden über die Zenodo-Anbindung mit DOI archiviert;
Zenodo liest dafür [.zenodo.json](.zenodo.json). Beide Dateien müssen
übereinstimmen (geprüft von `tests/test_citation.py`).

## Lizenz

MIT. Mitgelieferte Drittsoftware: [packaging/THIRD_PARTY.txt](packaging/THIRD_PARTY.txt).

Die Pakete enthalten Qt 6 und PySide6 unter der LGPL-3.0 (unverändert,
dynamisch eingebunden, austauschbar). Den vollständigen Quellcode der jeweils
mitgelieferten Qt-Version gibt es als Release
[`qt-src-<Version>`](https://github.com/effzett/pytlock/releases?q=qt-src).
Lizenztexte: `THIRD_PARTY_LICENSES.txt`, `LGPL-3.0.txt`, `GPL-3.0.txt` in jedem
Paket; im Programm unter Hilfe → Über pytlock.
