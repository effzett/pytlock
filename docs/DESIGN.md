# Entwurfsentscheidungen

## Zeitschloss: drand/tlock, quicknet

Die Datei wird per Identity-Based Encryption auf eine künftige drand-Runde
verschlüsselt (tlock, Gailly/Melissaris/Romailler, IACR ePrint 2023/189). Den
„privaten Schlüssel“ der Runde N bildet die BLS-Threshold-Signatur des
drand-Netzes über N. Sie entsteht erst zur Runde N. Vorher existiert der
Schlüssel nirgendwo: nicht lokal, nicht im Programm, nicht bei drand. Die
lokale Uhr wird nirgends als Schutz verwendet. Für die Restzeitanzeige und die
Prüfung, ob ein Zielzeitpunkt in der Zukunft liegt, nutzt pytlock die aktuelle
Rundennummer vom drand-Netz.

Gepinnt sind Chain-Hash, öffentlicher Schlüssel, Genesis, Periode und Schema
von quicknet (Quelle: drand/tlock `networks/fixed/fixed_test.go`). Bei jedem
Netzzugriff werden sie gegen `/info` des Relays geprüft. `tle` bekommt
zusätzlich den Chain-Hash mit `-c` und prüft den öffentlichen Schlüssel
selbst.

## Python-Anbindung: Go-CLI `tle` statt bittensor-drand

Geprüft am 01.11.2026:

- **bittensor-drand** verwendet ein eigenes AES-GCM-Format mit angehängter
  Rundennummer (Suffix `AES_GCM_`), kein age/tlock. Es ist mit `tle` nicht
  austauschbar. Das Repository ist archiviert, die Funktion ist in
  `bittensor-core` aufgegangen, das auf die Bittensor-Chain ausgerichtet ist
  und keine Windows-Wheels nennt. → verworfen.
- **tlock_age (Rust)** ist formatkompatibel, hat aber keine Python-Bindings,
  ist laut eigener Angabe nicht auditiert und wurde zuletzt 2024 gepusht.
  → verworfen.
- **tle (drand/tlock, Go)** ist die Referenzimplementierung, erzeugt
  age-Format und ist ein statisches Binary ohne CGO für macOS und Windows.
  → gewählt, Version `v1.2.0`. In CI wird es per `go install …@v1.2.0` aus
  den Quellen gebaut. Die Modulintegrität sichert `sum.golang.org`.

Datenfluss: Python liest die Quelldatei und hasht sie. Die Daten gehen über
stdin an `tle`, das Chiffrat kommt über stdout zurück und wird direkt ins ZIP
gestreamt. Es entstehen keine Klartext-Zwischendateien. Der Speicherbedarf
bleibt unabhängig von der Dateigröße.

## Einlieferungszeitstempel: RFC 3161

Standard ist DigiCert, Fallback FreeTSA (beide konfigurierbar in
`~/.pytlock.json`). Bis 0.5.4 war es umgekehrt; im Dezember 2026 beantwortete
FreeTSA über längere Zeit jede Anfrage mit HTTP 500 – auch von openssl gebaute,
mit und ohne Nonce. FreeTSA wird von einer Einzelperson ohne Verfügbarkeitszusage
betrieben, DigiCert ist der übliche Dienst beim Code-Signing; seine Wurzel steckt
in certifi und den Systemspeichern, was die Prüfung durch Dritte vereinfacht.

Fehlerbehandlung (ab 0.5.5): Antwortet eine TSA mit einem HTTP-Fehler, wechselt
pytlock sofort zur nächsten; nur echte Netzfehler werden einmal wiederholt. Eine
ausgefallene TSA rückt für 15 Minuten ans Ende der Liste (je Prozess), damit eine
Serie nicht bei jeder Datei erneut auf sie wartet; ausgelassen wird sie nie, falls
die anderen auch versagen. Hinweise nennen die Ursache (HTTP-Status,
Zeitüberschreitung) und erscheinen einmal je Ausfall statt je Anfrage. Pro Container werden zwei Tokens geholt: einer über das
Chiffrat und einer über das gesalzene Klartext-Commitment (Begründung in
FORMAT.md). pytlock prüft jedes Token vollständig:

- Status, MessageImprint und Nonce
- CMS-Signatur über die signierten Attribute
- messageDigest und ESS-signingCertificate(v2)
- EKU timeStamping
- Gültigkeit zum Stempelzeitpunkt
- Kette bis zu einem Vertrauensanker (gebündelte PEMs plus certifi)

Die Prüflogik ist in beide Richtungen gegen `openssl ts` getestet.

## Bedrohungsmodell

Geschützt wird gegen den Nutzer selbst und gegen Dritte mit Dateizugriff vor
dem Zielzeitpunkt. Folgende Annahmen und Grenzen gelten:

- **Vertrauen in drand:** Wenn mindestens so viele League-of-Entropy-Knoten
  kolludieren, wie der Threshold verlangt, können sie die Rundensignatur
  vorzeitig berechnen.
- **Klartext beim Verschlüsseln:** Die Originaldatei bleibt liegen. Sicheres
  Löschen ist auf SSDs, APFS-Snapshots und Backups nicht zuverlässig. Die GUI
  weist darauf hin.
- **Arbeitsspeicher:** Während des Verschlüsselns liegen Klartextblöcke und
  das Salt im RAM, möglicherweise auch im Swap. Python kann Speicher nicht
  verlässlich überschreiben.
- **Nach dem Zielzeitpunkt:** Die Rundensignatur ist öffentlich und bleibt es.
  Ab dann ist der Container nur so vertraulich wie sein Speicherort.
- **Metadaten:** Größe und Zielzeitpunkt sind offen.
- **TSA:** Die Zeitstempel belegen, dass genau diese Daten spätestens zur
  genTime existierten. Sie belegen nicht, wer sie eingeliefert hat.

## Selbstentschlüsselnde HTML-Datei

Anforderung: Empfänger sollen ohne pytlock entschlüsseln können.

- **Verworfen: ausführbares SFX-Archiv.** Pro Betriebssystem ein eigenes
  Programm; auf macOS (Apple Silicon) zerstört angehängte Nutzlast die
  Pflicht-Signatur; unsignierte .exe werden von Mailservern und SmartScreen
  blockiert; mit Python/Qt 60–200 MB pro Datei.
- **Gewählt: HTML mit tlock-js.** tlock-js ist die JavaScript-Implementierung
  von drand und entschlüsselt tle-Chiffrate. Die Datei enthält kein Programm im
  Sinne des Betriebssystems, läuft in jedem aktuellen Browser und braucht keine
  Signatur. tlock-js 0.9.0 wird nicht mehr aktiv gepflegt (letzter Commit
  03/2024); deshalb ist eine geprüfte Fassung fest eingebettet (gepinnte
  Versionen, reproduzierbarer Bau, Prüfsumme im Test).
- **Kompatibilität** wird ohne Internet geprüft: Ein lokales Test-drand mit
  eigenem BLS-Schlüssel (`tests/fixtures/fakenet.json`) bedient `tle` und den
  Seitencode; `tle` verschlüsselt, der ausgelieferte Seitencode entschlüsselt
  unter Node (`tests/test_sfx_interop.py`). Ein Live-Test macht dasselbe gegen
  das echte quicknet.
- **Grenzen:** Der Browser hält alles im Speicher. Gemessen unter Node mit dem
  Seitencode: Spitzenbedarf etwa das 40-Fache der Dateigröße (10 MB → 0,5 GB,
  50 MB → 2,2 GB; 50 MB dauern rund 12 s). Den Großteil verursacht tlock-js,
  das das Chiffrat als Zeichenkette verarbeitet. Grenze daher 20 MB
  (≈ 1 GB). Mit eigener blockweiser age-Entschlüsselung wären etwa 200 MB
  möglich (offen). Für `.pytlock` gilt keine Grenze, dort streamt pytlock. Die RFC-3161-Prüfung mit
  Zertifikatskette bleibt pytlock/openssl vorbehalten. Content-Security-Policy:
  keine externen Skripte, Netzzugriff nur per HTTPS.
- **Sicherheit unverändert:** Die Seite kann nichts, was ein Angreifer nicht
  auch mit `tle` könnte; der Schlüssel existiert vor der Zielrunde nicht.
- **Relays (ab 0.5.6):** Eingebaut sind die eigenen Relays aus den
  Einstellungen und immer alle öffentlichen der League of Entropy (fünf
  Adressen bei drei Betreibern). Die Seite fragt sie gleichzeitig, das erste
  gültige gewinnt; tote oder hängende Relays kosten keine Zeit. Ausgegraut wird
  beim Verschlüsseln bewusst nichts: Ausfälle drohen erst Jahre später, und ein
  heute aussortiertes Relay fehlte dann womöglich. Als letzte Rettung erscheint
  – nur wenn gar keine Verbindung zustande kommt – ein eingeklapptes Feld
  „Anderes drand-Relay angeben“ (nur HTTPS, wegen der CSP). Gefahrlos, weil
  jede Antwort gegen den eingebauten öffentlichen Schlüssel geprüft wird. Der
  Live-Test im Release-Lauf meldet für jedes Relay, ob es quicknet liefert und
  den CORS-Header für lokal geöffnete Dateien (`Origin: null`) setzt. Stand
  12/2026: api, api2, api3.drand.sh und Cloudflare liefern beides; StorSwift
  antwortete von keinem GitHub-Runner (Zeitüberschreitung) und steht deshalb
  zuletzt – parallel kostet es die Seite nichts.
- **Vorauswahl (ab 0.5.6):** In der Oberfläche sind beide Formate
  vorgewählt. Ist die Quelle zu groß, fällt HTML weg und kommt automatisch
  zurück, sobald eine passende Quelle gewählt ist – außer man hat es selbst
  abgewählt. In Serien verhindert eine zu große Quelle bei gewähltem HTML den
  Start mit klarer Meldung, statt mitten im Lauf zu scheitern.

## Packaging

PyInstaller, onedir, mit `tle` unter `bin/`. Daraus entstehen:

- macOS: `.app` für arm64 in einem DMG (`hdiutil`, mit Verknüpfung auf
  /Applications), Skript `packaging/macos/build_dmg.sh`.
- Windows: Inno-Setup-Installer (`packaging/windows/pytlock.iss`). Standard ist
  die Installation „nur für mich“ ohne Adminrechte; „für alle Benutzer“ ist im
  Dialog wählbar. Zusätzlich ein portables ZIP.
- Linux: `.deb` für amd64 (`packaging/linux/build_deb.sh`), Programm unter
  /opt/pytlock, Symlink /usr/bin/pytlock, Desktop-Eintrag. Gebaut auf Ubuntu
  22.04 wegen glibc 2.35, damit es auch auf Debian 12 läuft. Die
  Qt-Plattformbibliotheken (xcb, wayland) stehen in `Depends` und werden von
  apt nachinstalliert.

**Kommandozeile im Paket (ab 0.5.1):** Ein Programm für beides. Der Einstieg
`pytlock/launch.py` startet ohne Argumente die GUI, mit Argumenten die
Kommandozeile; das `-psn_…`-Argument älterer macOS-Finder wird ignoriert.
Unter Windows hat ein Fensterprogramm keine Konsole, deshalb baut die Spec
zusätzlich `pytlock-cli.exe` (Konsolenprogramm aus derselben Analyse, teilt
`_internal`, kostet nur die kleine Exe). Wird `pytlock.exe` trotzdem mit
Argumenten im Terminal aufgerufen, hängt es sich an dessen Konsole
(`AttachConsole`). Ausgabe unter Windows in UTF-8. Unter macOS legt pytlock
keinen Befehl im PATH an – das bräuchte Adminrechte oder ein Installationsskript;
die LIESMICH beschreibt ein Wrapper-Skript in `~/bin` (kein Symlink, damit der
PyInstaller-Bootloader seine Dateien sicher relativ zur App findet). Der
Release-Lauf prüft `--version`, `series --help` und eine Fehlermeldung aus
dem fertigen Paket.

**Lizenzpflichten Qt/PySide6 (ab 0.9.0):** pytlock (MIT) liefert Qt und
PySide6 unter der LGPL-3.0 mit. Umgesetzt:

- Nur `PySide6-Essentials` (das Vollpaket zieht Addons mit Nur-GPL-Modulen wie
  Qt Virtual Keyboard und sogar WebEngine nach). Die Version steht fest in
  `packaging/constraints.txt` (CI und Release installieren mit `-c`); in
  `pyproject.toml` nur eine Untergrenze, damit lokale Umgebungen (VM, glibc
  2.35) weiter installierbar bleiben.
- Quellcode: Workflow `qt-sources.yml` (manuell, Eingabe Qt-Version) lädt die
  unveränderten Archive von download.qt.io (qtbase, qtsvg, qtimageformats,
  qtwayland, qttranslations, pyside-setup) und legt sie mit SHA256SUMS als
  Release `qt-src-<Version>` ab. Ein Link auf qt.io allein genügt nach Qt-FAQ
  nicht; GPL-3.0 §6(d) erlaubt zwar fremde Server, man bleibt aber für die
  Verfügbarkeit verantwortlich. Der Release-Workflow bricht ab, solange der
  passende `qt-src`-Tag fehlt.
- `packaging/check_qt_bundle.py` prüft nach PyInstaller, dass nur Qt-Module
  aus dieser Quellenliste im Paket stecken und nichts von Qt Virtual Keyboard.
  Die Spec filtert Virtual Keyboard, Qml/Quick und Pdf zusätzlich heraus.
  v0.8.0 enthielt diese Teile noch (über das Vollpaket PySide6).
- `packaging/collect_licenses.py` erzeugt beim Bau `THIRD_PARTY_LICENSES.txt`:
  LGPL-Hinweis mit Qt-Version, Austauschpfaden und Quellcode-Link, die
  Übersicht `THIRD_PARTY.txt`, Lizenztexte der Python-Laufzeit und -Pakete,
  der in `tle` einkompilierten Go-Module (`go version -m`, Texte aus dem
  Modul-Cache) und ICU (nur Linux-Wheels).
- In jedem Paket: LICENSE, LGPL-3.0.txt, GPL-3.0.txt, THIRD_PARTY_LICENSES.txt
  (Windows/Linux neben dem Programm, macOS im DMG-Ordner „Lizenzen“ und im
  Bundle, .deb zusätzlich unter /usr/share/doc/pytlock).
- Programm: Menü Hilfe mit „Über pytlock“ (Qt-Version, LGPL, Quellcode-Link),
  „Lizenzen von Drittsoftware“ und „Über Qt“.
- onedir statt onefile, damit die Qt-Bibliotheken austauschbar bleiben.

Neue Qt-Version: `packaging/constraints.txt` ändern, `qt-sources.yml` mit
derselben Version starten, dann taggen. Taucht ein neues Qt-Modul im Paket
auf, schlägt der Paket-Check fehl; dann Lizenz prüfen und Modul in
`check_qt_bundle.py` und `qt-sources.yml` ergänzen (beide lesen dieselbe Liste).

Vorerst ohne Signatur. Signierung und Notarisierung lassen sich später über
GitHub Secrets nachrüsten. Ein DMG ändert nichts am Startproblem nicht
notarisierter Apps nach Browser-Download unter macOS 27.

## Ordner verschlüsseln (ab 0.3.0)

Ein Ordner wird als ZIP verschlüsselt, nicht als eine Sammlung einzelner
Container: ein Zielzeitpunkt, ein Paar Zeitstempel, eine Datei. Für
unterschiedliche Freigabezeitpunkte verschlüsselt man mehrere Ordner.

- **Kein neues Format.** Das ZIP ist einfach der Klartext. Kennzeichen und
  Ordnername stehen nur im zeitgesperrten `secret.age`, damit vor dem
  Zielzeitpunkt weder Datei- noch Ordnernamen sichtbar sind. Ältere
  pytlock-Versionen und `tle -d` liefern ein normales ZIP.
- **ZIP statt tar:** Explorer und Finder öffnen ZIP ohne Zusatzprogramm. Das
  zählt bei der selbstentschlüsselnden Datei, die unter Windows im Browser
  ein `Ordner.zip` speichert.
- **Datenstrom:** Ein Hintergrundthread schreibt das ZIP in eine begrenzte
  Warteschlange, `tle` liest daraus. Das Ausgabeobjekt hat bewusst kein
  `tell()`, damit `zipfile` Datendeskriptoren schreibt und nie zurückspult
  (unter Windows liefert `tell()` auf Pipes keine verlässliche
  Fehlermeldung). Es entsteht keine Klartext-Zwischendatei.
- **Entschlüsseln:** Erst entsteht das ZIP als versteckte Datei im Zielordner,
  dann werden alle Hashes geprüft, danach wird ausgepackt. Kurzzeitig wird
  also der doppelte Platz gebraucht. Ausgepackt wird in `<Name>.part`, das
  am Ende umbenannt wird; bei Abbruch bleibt nichts Halbes zurück.
- **Plattformen:** Namen werden beim Packen nach NFC normalisiert (macOS
  liefert oft NFD) und beim Auspacken für das System bereinigt, auf dem
  pytlock läuft (Tabelle in FORMAT.md). Unter Windows gelten immer die
  Windows-Regeln, auch wenn ein anderer Zielwert übergeben wird: `:` würde
  sonst einen NTFS-Datenstrom anlegen, `\` wäre ein Pfadtrenner.
  Kollisionen werden zusätzlich am Dateisystem selbst geprüft, damit auch
  exFAT-Sticks unter Linux oder groß-/kleinschreibungsempfindliches APFS
  richtig behandelt werden. Beim Packen meldet pytlock Namen, die auf einem
  anderen System angepasst würden, als Hinweis.
- **Nicht übernommen** werden Symlinks und Junctions (sie könnten auf Dateien
  außerhalb des Ordners zeigen), Sonderdateien sowie Systemdateien wie
  `.DS_Store` oder `Thumbs.db`. Unlesbare Dateien brechen das Verschlüsseln
  ab, statt ein unvollständiges Archiv zu erzeugen.
- **Sicherheit beim Auspacken:** `..`, absolute Pfade und Symlink-Einträge
  werden abgewiesen, zusätzlich wird jeder Zielpfad gegen den Zielordner
  geprüft. Das gilt auch, wenn der Container von jemand anderem stammt.
- **Tests:** Die Namensregeln aller drei Systeme laufen auf jedem Runner
  (simuliertes Zielsystem), die Roundtrips zusätzlich echt auf macOS,
  Windows und Linux in der CI-Matrix.

## Serien (ab 0.5.0)

Eine Serie ist nur eine Schleife um die Einzelverschlüsselung: jede Datei wird
genau so verschlüsselt wie von Hand, mit eigener drand-Runde und eigenen
Zeitstempeln. Es gibt keinen gemeinsamen Schlüssel und keine Abhängigkeit der
Container untereinander.

- **Seriendatei statt Datenbank:** ein JSON neben den Quellen, relative Pfade,
  atomar geschrieben (`.tmp` + Umbenennen) nach jedem Eintrag. Ein Absturz oder
  Abbruch verliert höchstens den laufenden Eintrag.
- **Zuordnung:** Ausgabenamen mit Nummer und Datum; das eigentliche Mapping
  Quelle → Ausgabe steht in `results`. Mehrere Dateien zum selben Termin sind
  erlaubt; sie werden als Hinweis gemeldet, nicht als Fehler.
- **Öffentliche Bezeichnung (`label`):** bewusst unverschlüsselt, damit Lernende
  vor dem Termin sehen, welche Datei zu welcher Aufgabe gehört. Wer das nicht
  will, lässt sie leer. Sie wird überall als Text angezeigt (Qt `PlainText`,
  Browser `textContent`), nie als HTML.
- **Prüfung vor dem Lauf:** fehlende Quellen, Termine in der Vergangenheit und
  vorhandene Ausgaben verhindern den Start. Der Vergleich mit der lokalen Uhr ist
  hier nur Bedienhilfe – die Sicherheit hängt weiterhin allein an der drand-Runde.
- **Wanduhrzeit:** Termine werden als Ortszeit geplant und erst beim
  Verschlüsseln in UTC umgerechnet; so bleibt „jeden Dienstag 8:00“ über die
  Zeitumstellung stabil.
- **Oberfläche (ab 0.5.2):** Der Reiter ist das Modell – aus den Eingaben
  entsteht bei jeder Änderung eine `Series`, deren Plan und Prüfung live
  angezeigt werden. Start nur ohne offene Fehler. Eine vorhandene Seriendatei
  wird nie überschrieben, außer sie wurde geöffnet (dann wird sie
  weitergeführt). Fortschritt je Zeile über eigene Qt-Signale aus dem
  Hintergrund-Thread.
- **Kalender (ab 0.5.4):** `.ics` nach RFC 5545, ein Termin je Freigabezeit
  (gleiche Zeiten zusammengefasst), 15 Minuten lang, Zeiten in UTC. Der Titel
  enthält nur Serienname und Bezeichnung bzw. Nummer – der Originalname der
  Datei soll bis zur Freigabe verborgen bleiben, und Kalender werden oft geteilt.
  UID aus Serienname, Zeit und Nummer: erneuter Import aktualisiert statt zu
  verdoppeln, solange Name und Reihenfolge gleich bleiben.
- **Keine Feiertage:** „Werktags“ heißt Mo–Fr. Feiertage sind regional
  verschieden; einzelne Termine lassen sich festlegen (`pinned`).

## Kennzeichen und Nummerierung (ab 0.6.0)

Anlass: Lösungen mehrerer Jahrgänge in einem Repository, gemischt aus
Einzeldateien und Serien. Ein optionales Kennzeichen (z. B. `fi-2026`) ergibt
einheitlich `<kennzeichen>-<nr>-<JJJJMMTT>`. Die Nummer ist die nächste freie
je Kennzeichen im Zielordner (gezählt werden nur Namen genau dieses Musters).
Eine Serie legt ihre Startnummer beim Anlegen fest und speichert sie; sonst
würden sich die Namen offener Einträge nach jedem fertigen verschieben. Ohne
Kennzeichen bleibt alles wie bisher. Vorbereitung für das Kennwort: Das
Kennzeichen wird dort zum vorbelegten Kennwort-Hinweis.

Ab 0.7.0 gibt es kein eigenes Namensfeld für Serien mehr: Serienname ist der
Dateiname der Seriendatei. Vorher konnten Name, Dateiname und Kennzeichen drei
verschiedene Bezeichnungen für dieselbe Serie sein. Der Dateiname wird aus dem
Kennzeichen vorgeschlagen, solange man ihn nicht selbst gewählt hat.

Ab 0.7.2 kann die Bezeichnung zusätzlich in den Dateinamen, hinter das Datum:
`<kennzeichen>-<nr>-<datum>-<bezeichnung>`. Kein Sicherheitsverlust, die
Bezeichnung ist ohnehin öffentlich. Hinter dem Datum, damit Sortierung und
Nummernsuche unverändert bleiben; nur ASCII, damit Git, macOS (NFD) und Windows
dieselben Namen sehen. Bei Serien ist das Bezeichnungsfeld nur eine Vorlage;
maßgeblich ist jede Zeile. Sind Zeilen einzeln vergeben, bleibt die Vorlage
leer und überschreibt die Zeilen erst nach Rückfrage.

## Einlieferungsbeleg und Serienliste (ab 0.5.7)

Zwei PDF-Dokumente für den Ersteller, kein Nachweis für Dritte:

- **Einlieferungsbeleg** (Knopf „Beleg (PDF) …“ nach dem Verschlüsseln):
  Originalname und Pfad, SHA-256 des Inhalts, Name und SHA-256 jeder Ausgabe,
  Bezeichnung, Freigabe mit drand-Runde, SHA-256 des Chiffrats, beide
  Zeitstempel. Nur in diesem Moment möglich – danach ist der Originalname bis
  zur Freigabe im Container verborgen.
- **Serienliste** („Liste (PDF) …“ im Serien-Reiter): Nr., Termin,
  Bezeichnung, Original, Ausgaben, Status (fertig mit Kurz-Prüfsumme).
- Beide tragen deutlich „Nur für den Ersteller“: Originalname und
  unverschlüsselter Hash verraten Inhalte (eine erratene Lösung ließe sich per
  Hash bestätigen). Der Beleg sagt ausdrücklich, dass Container und Zeitstempel
  der Nachweis sind, nicht das Blatt.
- **Kein PDF auf der HTML-Seite:** Die Seite prüft die Zeitstempel nicht
  vollständig; ein PDF von dort sähe amtlicher aus, als es ist. Wer festhalten
  will, was die Seite zeigt, nutzt die Druckfunktion des Browsers.
- Ein **Prüfbericht nach dem Entschlüsseln** (vollständig geprüfte Stempel,
  Commitment) ist zurückgestellt; sinnvoll zusammen mit „nur stempeln“.
- **Technik:** `report.py` erzeugt HTML ohne Qt (testbar); `gui/report_pdf.py`
  druckt es mit `QTextDocument` + `QPdfWriter`. Qt-Richtext beachtet Breiten
  und Abstände nur als HTML-Attribute. Qt 6.8.0 schließt das Info-Wörterbuch
  des PDFs nicht ab (strenge Leser wie poppler melden „Dictionary key must be a
  name object“); pytlock ersetzt die Stelle längengleich, sodass die
  xref-Offsets stimmen.

## Zweisprachigkeit Deutsch/Englisch (ab 0.4.0)

- **Eigener Katalog statt Qt Linguist:** Texte erscheinen in der GUI, auf der
  Kommandozeile (ohne Qt) und als Fehlermeldungen aus `core`, `folder`, `tsa`
  usw. Qts `tr()`/`.qm`-Weg erreicht nur die Qt-Fenster und bräuchte einen
  zusätzlichen Build-Schritt. Deshalb `strings_de.py` und `strings_en.py` mit
  denselben Namen; `strings.py` schlägt bei jedem Zugriff (`S.NAME`) in der
  aktuellen Sprache nach. `tests/test_i18n.py` prüft gleiche Namen, gleiche
  Platzhalter und dass im englischen Katalog keine Umlaute stehen.
- **Qt** liefert nur die Systemsprache (`QLocale.uiLanguages`) und übersetzt
  seine eigenen Standardtexte über `qtbase_de.qm` aus PySide6.
- **Sprachwahl:** `PYTLOCK_LANG` vor gespeicherter Einstellung (`language` in
  `~/.pytlock.json`) vor Systemsprache; Deutsch, wenn das System deutsch ist,
  sonst Englisch. Ohne Aufruf von `set_language()` gilt Deutsch, damit Tests
  und Bibliotheksnutzung nicht von der Systemsprache abhängen.
- **Umschalten in der GUI** baut die Oberfläche neu auf und übernimmt alle
  Eingaben (Pfade, Zeit, Format, geprüfter Container). Während eines Vorgangs
  ist es gesperrt. Beim Speichern bleiben die übrigen Einträge der
  Einstellungsdatei unverändert; eine fremde, kaputte Datei wird nicht
  überschrieben.
- **Selbstentschlüsselnde Seite:** eigene Wörterbücher (`UI` in der Seite,
  `MSG` in `sfx-core.js`), Sprache nach der Browsersprache des Empfängers, nicht
  nach der des Absenders. `tests/js/run_page.cjs` führt die komplette
  Seitenlogik mit einer DOM-Attrappe unter Node aus.
- **LIESMICH.txt im Container** ist immer zweisprachig, weil Absender und
  Empfänger verschiedene Sprachen sprechen können.
- **Nicht übersetzt:** die Formatbeschreibung (FORMAT.md, DESIGN.md) und das
  LaTeX-Handbuch; es gibt eine englische README.

## Kennwort als zweites Schloss (ab 0.7.0)

Anlass: Lösungen mehrerer Jahrgänge in einem gemeinsamen privaten Repository.
Nach der Freigabe soll nur der jeweilige Jahrgang öffnen können.

- Verschachtelt statt eigenes Verfahren: innen age mit scrypt-Empfänger,
  außen tlock. Beides Standard, ohne pytlock mit `tle` und `age` zu öffnen.
- Eigene Umsetzung von age/scrypt (`agepw.py`, Standardbibliothek plus
  `cryptography`) statt eines weiteren Binärprogramms; streamend wie bisher.
  Gegenprobe mit der age-Referenzbibliothek in der Release-CI
  (`tests/interop/agepw`), die HTML-Seite nutzt eine zweite, unabhängige
  Umsetzung (noble-hashes, stablelib) und wird gegen Python getestet.
- Beide tlock-Teile bekommen die Schicht, sonst wären Originalname und Salt
  nach der Freigabe ohne Kennwort lesbar.
- Container mit Kennwort sind Version 2, damit ältere pytlock-Versionen sie
  klar ablehnen.
- Ein Kennwort je Datei. Mehrere alternative Kennwörter gingen nur mit einem
  eigenen Verfahren und brächen die Kompatibilität mit age.
- Das Kennwort wird nirgends gespeichert (auch nicht in der Seriendatei). Im
  Beleg steht es nur auf ausdrücklichen Wunsch, dann dunkelrot und mit
  „STRENG VERTRAULICH“ auf jeder Seite.
- Zuerst die Zeit, dann das Kennwort: Vor der Zielrunde meldet pytlock nur die
  Restzeit; nach dem Kennwort wird erst gefragt, wenn entschlüsselt werden kann.
- scrypt-Aufwand: age-Standard 2^18 (≈ 256 MB, im Browser unter 1 s je Schicht
  auf einem aktuellen Rechner). Ältere Telefone brauchen spürbar länger.

Ab 0.8.0 bindet pytlock das Kennwort optional an das Kennzeichen: Gespeichert
wird nur ein Prüfwert (scrypt, eigenes Salt, Aufwand wie die Kennwortschicht)
und der Hinweis, nie das Kennwort. Der Prüfwert dient als Wachhund gegen den
typischen Fehler beim Jahrgangswechsel (altes Kennwort für neues Kennzeichen
oder umgekehrt). Bewusst kein Speichern im Schlüsselbund: Wer das Kennwort
nie mehr tippt, vergisst es irgendwann.

Grenzen: Der Schutz ist nur so gut wie die Geheimhaltung des Kennworts; ein
Kurskennwort verbreitet sich leicht. Kurze Kennwörter lassen sich nach der
Freigabe durchprobieren (scrypt verteuert das nur). Ein vergessenes Kennwort
lässt sich nicht wiederherstellen.
