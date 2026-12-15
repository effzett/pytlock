"""Deutsche Texte. Jeder Name muss es auch in strings_en.py geben
(tests/test_i18n.py prüft Namen und Platzhalter)."""

APP_TITLE = "pytlock – Zeitschloss für Dateien"
APP_CONTACT = "fz@zenmeister.de"
TAB_ENCRYPT = "Verschlüsseln"
TAB_DECRYPT = "Entschlüsseln"

LBL_SOURCE = "Datei oder Ordner:"
LBL_TARGET = "Entschlüsselbar ab:"
LBL_TARGET_UTC = "verbindlich: drand-Runde {round} · {utc} UTC"
LBL_OUTPUT = "Ausgabe:"
LBL_CONTAINER = "pytlock-Datei:"
LBL_OUTDIR = "Zielordner:"
DROP_HINT = "Datei oder Ordner hierher ziehen oder auswählen"
DROP_HINT_CONTAINER = "pytlock-Datei hierher ziehen oder auswählen"

BTN_CHOOSE = "Auswählen …"
BTN_CHOOSE_FILE = "Datei …"
BTN_CHOOSE_DIR = "Ordner …"
BTN_ENCRYPT = "Zeitgesperrt verschlüsseln"
BTN_DECRYPT = "Entschlüsseln"
BTN_CHECK = "Prüfen"
BTN_CANCEL = "Abbrechen"

PH_ENCRYPT = "Verschlüssele …"
PH_DECRYPT = "Entschlüssele …"
PH_TIMESTAMP = "Hole Zeitstempel …"
PH_HASH = "Prüfe Chiffrat …"
PH_EXTRACT = "Packe aus …"
PH_CONNECT = "Verbinde mit drand …"

MSG_DONE_ENCRYPT = (
    "Fertig.\n\nDatei: {output}\nEntschlüsselbar ab: {unlock} (drand-Runde {round})\n"
    "Einlieferung bestätigt: {submitted} ({tsa})"
)
GRP_FORMAT = "Ausgabe als (eine oder beide)"
LBL_ALSO = "zusätzlich: {path}"
MSG_ALSO = "\nZusätzlich: {path}"
RB_PYTLOCK = "pytlock-Datei (.pytlock)"
DESC_PYTLOCK = (
    "Für Empfänger mit pytlock. Keine Größengrenze; Zeitstempel vollständig prüfbar."
)
RB_SFX = "Selbstentschlüsselnde Datei (.tlock.html)"
DESC_SFX = (
    "Öffnet sich in jedem Browser – der Empfänger braucht kein pytlock. Höchstens {max_mb} MB, "
    "weil der Browser die Datei beim Entschlüsseln vollständig im Speicher hält."
)
LBL_SFX_TOO_BIG = (
    "Nicht möglich: Die Datei ist {size_mb} MB groß, erlaubt sind höchstens {max_mb} MB "
    "(der Browser müsste sie vollständig im Speicher halten). Als pytlock-Datei gibt es "
    "keine Größengrenze."
)
LBL_SFX_TOO_BIG_DIR = (
    "Nicht möglich: Der Ordner enthält mehr als {max_mb} MB (der Browser müsste alles "
    "vollständig im Speicher halten). Als pytlock-Datei gibt es keine Größengrenze."
)
MSG_DONE_SFX = (
    "\n\nDie Datei lässt sich ab dem Zielzeitpunkt in jedem Browser öffnen und "
    "entschlüsseln – auch ohne pytlock."
)
FILTER_PYTLOCK = "pytlock (*.pytlock)"
FILTER_SFX = "Selbstentschlüsselnd (*.tlock.html)"
FILTER_OPEN = "pytlock (*.pytlock *.tlock.html);;Alle Dateien (*)"
MSG_DONE_DECRYPT = "Entschlüsselt nach:\n{output}\n\nGröße: {size} Bytes"
MSG_DONE_DECRYPT_DIR = (
    "Entschlüsselt nach:\n{output}\n\n{files} Dateien in {dirs} Unterordnern, {size} Bytes"
)
MSG_FOLDER_CONTENT = "\nInhalt: Ordner „{name}“ mit {files} Dateien in {dirs} Unterordnern"
MSG_RENAMED = (
    "\n\nUmbenannt, weil der Name auf diesem System nicht erlaubt ist oder doppelt "
    "vorkäme ({n}):\n{items}"
)
MSG_SKIPPED = "\n\nNicht übernommen ({n}):\n{items}"
MSG_IGNORED = "\n\nSystemdateien weggelassen (z. B. .DS_Store, Thumbs.db): {n}"
MSG_PORTABILITY = (
    "\n\nHinweis – diese Namen werden beim Entschlüsseln auf einem anderen System "
    "angepasst ({n}):\n{items}"
)
MORE_ITEMS = "… und {n} weitere"


def fmt_items(items: list[str], limit: int = 15) -> str:
    lines = [f"  {x}" for x in items[:limit]]
    if len(items) > limit:
        lines.append("  " + MORE_ITEMS.format(n=len(items) - limit))
    return "\n".join(lines)
MSG_NOT_YET = (
    "Noch gesperrt.\n\nEntschlüsselbar ab {unlock}.\n"
    "Restzeit laut drand-Netz: {remaining}"
)
MSG_TARGET_PAST = "Der gewählte Zeitpunkt liegt in der Vergangenheit."
MSG_NO_NETWORK = (
    "Keine Verbindung.\n\nZum Verschlüsseln (Zeitstempel, drand) und Entschlüsseln "
    "wird eine Internetverbindung benötigt.\n\nDetails: {detail}"
)
MSG_TSA = (
    "Zeitstempel konnte nicht eingeholt werden.\n\nDetails: {detail}"
)
MSG_NO_TLE = "Das Hilfsprogramm „tle“ fehlt.\n\n{detail}"
MSG_ERROR = "Fehler:\n\n{detail}"
ASK_QUIT_RUNNING = (
    "Es läuft noch ein Vorgang.\n\nAbbrechen und pytlock beenden? Angefangene "
    "Ausgabedateien werden entfernt, das Original bleibt unverändert."
)
MSG_QUIT_WAIT = (
    "Der Vorgang wird abgebrochen. Er wartet gerade noch (z. B. auf eine Antwort aus dem "
    "Netz); pytlock schließt sich, sobald er beendet ist."
)
STATUS_READY = "Bereit"
STATUS_BUSY = "Läuft: {phase}"
MSG_CANCELLED = "Abgebrochen. Es wurde keine Ausgabedatei angelegt."
MSG_SOURCE_WARNING = (
    "Hinweis: Das Original (Datei oder Ordner) bleibt unverändert liegen. Wer es vor dem "
    "Zielzeitpunkt nicht lesen können soll, muss es selbst entfernen – auf SSDs, in APFS-Snapshots "
    "und Backups ist das nicht zuverlässig möglich."
)

INFO_TEMPLATE = (
    "Entschlüsselbar ab: {unlock}  (drand-Runde {round})\n"
    "Eingeliefert: {submitted}\n"
    "Zeitstempel: {stamps}\n"
    "Chiffrat unverändert: {payload_ok}"
)
STAMP_OK = "{covers}: {time} ({tsa}, Kette {chain})"
CHAIN_OK = "geprüft"
CHAIN_NOK = "nicht geprüft"
YES = "ja"
NO = "NEIN"
UNKNOWN = "–"


def fmt_duration(seconds: int) -> str:
    d, rem = divmod(int(seconds), 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    parts = []
    if d:
        parts.append(f"{d} Tag{'e' if d != 1 else ''}")
    if h or d:
        parts.append(f"{h} Std.")
    if m or h or d:
        parts.append(f"{m} Min.")
    parts.append(f"{s} Sek.")
    return " ".join(parts)


# --- Sprache -------------------------------------------------------------------
MENU_LANGUAGE = "Sprache / Language"
MSG_LANGUAGE_BUSY = "Die Sprache lässt sich umstellen, sobald der laufende Vorgang beendet ist."
DEFAULT_FOLDER_NAME = "Ordner"

# --- Kommandozeile -------------------------------------------------------------
CLI_ENCRYPT = "Datei oder Ordner zeitgesperrt verschlüsseln"
CLI_FILE_OR_DIR = "Datei oder Ordner"
CLI_AT = "Zielzeit: ISO-8601 (z. B. 2027-01-01T12:00) oder Dauer (30m, 12h, 7d)"
CLI_HTML = "Kurzform für --format html"
CLI_FORMAT = ("Ausgabe: pytlock (Standard), html (selbstentschlüsselnd, im Browser zu öffnen) "
              "oder both (beide aus demselben Container)")
CLI_DECRYPT = "pytlock-Datei (.pytlock oder .tlock.html) entschlüsseln"
CLI_DIR = "Zielordner (Standard: neben der Eingabe)"
CLI_INFO = "Metadaten und Zeitstempel anzeigen"
CLI_LANG = "Sprache der Ausgaben (de oder en; Standard: Einstellung bzw. Systemsprache)"
CLI_WARNING = "Warnung:"

# --- Fehlermeldungen: Container ------------------------------------------------
E_NOT_YET = "Noch {seconds} s bis Runde {round}"
E_NO_FREE_NAME = "Kein freier Dateiname für {path}"
E_TARGET_PAST = ("Der Zielzeitpunkt liegt laut drand in der Vergangenheit "
                 "(Runde {round} ≤ aktuelle Runde {latest}).")
E_NOT_FOUND = "Nicht gefunden: {path}"
E_NO_SOURCE = "Keine Datei und kein Ordner gewählt."
E_NO_OUTPUT = "Keine Ausgabedatei angegeben."
E_NOT_ABSOLUTE = "Bitte einen vollständigen Pfad angeben, am einfachsten über „Auswählen …“: {path}"
E_OUTPUT_IS_DIR = "Die Ausgabe ist ein Ordner, erwartet wird ein Dateiname: {path}"
E_OUTPUT_IS_SOURCE = "Die Ausgabe darf nicht die Quelle selbst sein, sonst würde das Original überschrieben: {path}"
E_OUTDIR_MISSING = "Zielordner nicht gefunden: {path}"
E_OUTPUT_EXISTS = "Die Ausgabedatei gibt es schon und wird nicht überschrieben: {path}"
ASK_OVERWRITE = ("Die Ausgabedatei gibt es schon:\n{path}\n\nÜberschreiben? Ihr bisheriger "
                 "Inhalt geht dabei verloren.")
CLI_OVERWRITE = "eine vorhandene Ausgabedatei überschreiben (sonst Abbruch)"
E_NOT_CONTAINER = "Keine pytlock-Datei: {detail}"
E_INCOMPLETE = "Container unvollständig, es fehlt: {missing}"
E_META_UNREADABLE = "Metadaten unlesbar: {detail}"
E_NO_META = "Keine pytlock-Metadaten"
E_VERSION = "Formatversion {version} wird nicht unterstützt"
E_CHAIN = "Unbekanntes drand-Netzwerk (Chain-Hash weicht ab)"
E_PASSWORD_REQUIRED = "Diese Datei ist zusätzlich mit einem Kennwort geschützt."
E_PASSWORD_WRONG = "Das Kennwort ist falsch."
E_PAYLOAD_PW = "Kennwortschicht beschädigt: {detail}"
E_SECRET = "secret.age fehlerhaft: {detail}"
E_HASH_PAYLOAD = "SHA-256 des Chiffrats weicht von den Metadaten ab"
E_HASH_PLAIN = "SHA-256 des Klartexts weicht ab"
E_COMMIT = "Commitment passt nicht zum Klartext"
E_EXTRACT = "Auspacken fehlgeschlagen: {detail}"
E_EXTRACT_KEPT = ("Auspacken fehlgeschlagen: {detail}\n\nDas entschlüsselte Archiv wurde "
                  "aufbewahrt: {path}")

# --- Fehlermeldungen und Hinweise: Ordner ---------------------------------------
P_CONTROL = "Steuerzeichen im Namen"
P_WIN_CHARS = 'unter Windows unzulässiges Zeichen (< > : " \\ | ? *)'
P_TRAILING = "Punkt oder Leerzeichen am Ende (unter Windows unzulässig)"
P_RESERVED = "unter Windows reservierter Name"
P_TOO_LONG = "Name länger als 255 Bytes"
P_ISSUE = "{path}: {issue}"
P_BAD_UTF8 = "{path}: Name nicht als UTF-8 lesbar, Zeichen ersetzt"
P_CASE = ("{path}: unterscheidet sich von „{other}“ nur in Groß-/Kleinschreibung "
          "oder Unicode-Form (wird unter Windows/macOS umbenannt)")
P_LONG_PATH = "{path}: sehr langer Pfad ({n} Zeichen)"
F_NOT_DIR = "Kein Ordner: {path}"
F_DIR_UNREADABLE = "Ordner nicht lesbar: {path}: {detail}"
F_FILE_UNREADABLE = "Datei nicht lesbar: {path}: {detail}"
F_UNREADABLE = "Nicht lesbar: {path}: {detail}"
F_SKIP_LINKDIR = "{path}/: Verknüpfung (Symlink/Junction) nicht aufgenommen"
F_SKIP_LINK = "{path}: Verknüpfung (Symlink) nicht aufgenommen"
F_SKIP_SPECIAL = "{path}: keine normale Datei, nicht aufgenommen"
F_NO_FREE_NAME = "Kein freier Name für {name}"
F_NO_SPACE = ("Zu wenig Speicherplatz im Zielordner: benötigt {need:.1f} MB, "
              "frei {free:.1f} MB")
F_OUTSIDE = "{path}: Pfad zeigt aus dem Ziel heraus"
F_LINK_NOT_CREATED = "{path}: Verknüpfung (Symlink) nicht angelegt"
F_EMPTY_NAME = "{path}: leerer Name"
F_RENAMED = "{old} → {new}"

# --- Fehlermeldungen: Zeitstempel (RFC 3161) -------------------------------------
T_DIGEST = "SHA-256-Digest erwartet"
T_NONE_VALID = "Keine TSA lieferte einen gültigen Zeitstempel: {errors}"
T_RETRY = "{tsa} antwortet nicht ({reason}) – neuer Versuch …"
T_NEXT = "{prev} ist gestört ({reason}) – nehme {tsa}"
T_HTTP = "Serverfehler HTTP {code} {reason}"
T_TIMEOUT = "keine Antwort nach {seconds} s"
T_HASH_UNSUPPORTED = "Nicht unterstützter Hash: {name}"
T_NO_CERT = "Signaturzertifikat der TSA nicht im Token enthalten"
T_KEYTYPE = "Nicht unterstützter Schlüsseltyp der TSA"
T_SIG = "CMS-Signatur ungültig"
T_NOT_TSR = "Antwort ist kein RFC-3161-TimeStampResp: {detail}"
T_REFUSED = "TSA verweigert: {status} {text}"
T_NOT_SIGNED = "Token ist kein CMS SignedData"
T_NO_TSTINFO = "Token enthält kein TSTInfo"
T_NOT_SHA256 = "TSA hat nicht SHA-256 gestempelt"
T_IMPRINT = "Gestempelter Hash passt nicht zu den Daten"
T_NONCE = "Nonce stimmt nicht überein"
T_CTYPE = "content-type-Attribut fehlt oder falsch"
T_MSGDIGEST = "messageDigest passt nicht zum TSTInfo"
T_ESSV2 = "signingCertificateV2 passt nicht zum TSA-Zertifikat"
T_ESS = "signingCertificate passt nicht zum TSA-Zertifikat"
T_NO_EKU = "TSA-Zertifikat hat keine EKU timeStamping"
T_EKU_CRIT = "EKU timeStamping ist nicht als kritisch markiert"
T_VALIDITY = "TSA-Zertifikat war zum Stempelzeitpunkt nicht gültig"
T_NO_ANCHOR = "Zertifikatskette der TSA führt zu keinem Vertrauensanker"
T_CHAIN_UNVERIFIED = "Zertifikatskette nicht verifiziert"

# --- Fehlermeldungen: selbstentschlüsselnde Datei, drand, tle --------------------
X_TOO_BIG = ("Die Datei ist zu groß für eine selbstentschlüsselnde HTML-Datei "
             "({size_mb:.1f} MB, höchstens {max_mb} MB). Der Browser müsste sie vollständig "
             "im Speicher halten. Bitte das Format „pytlock-Datei (.pytlock)“ wählen; dafür "
             "gibt es keine Größengrenze.")
X_SCRIPT = "{name} enthält '</script' und kann nicht eingebettet werden"
X_NOT_SFX = "Keine selbstentschlüsselnde pytlock-Datei"
X_NO_CONTAINER = "Kein eingebetteter Container gefunden"
X_INCOMPLETE = "Eingebetteter Container unvollständig"
X_EMPTY = "Eingebetteter Container ist leer"
D_NO_RELAY = "Kein drand-Relay erreichbar: {errors}"
D_MISMATCH = "drand-Info weicht ab bei {key}: {got} != {want}"
D_UNEXPECTED = "Unerwartete Antwort von drand: {detail}"
L_NOT_FOUND = ("Das Programm 'tle' wurde nicht gefunden. Installation: "
               "go install github.com/drand/tlock/cmd/tle@{version} "
               "oder PYTLOCK_TLE auf den Pfad setzen.")
L_START = "tle konnte nicht gestartet werden: {detail}"
L_EXIT = "tle beendet mit Code {code}: {msg}"

# --- Serie -----------------------------------------------------------------------
SER_BAD_FILE = "Keine pytlock-Seriendatei: {detail}"
SER_VERSION = "Version {version} der Seriendatei wird nicht unterstützt"
SER_BAD_RULE = "Unbekannte Wiederholung: {repeat} (erlaubt: täglich, werktags, wöchentlich, monatlich, einmalig)"
SER_BAD_EVERY = "Der Abstand muss mindestens 1 sein: {every}"
SER_EMPTY = "Die Serie enthält keine Dateien."
SER_MISSING = "Nr. {n}: Quelle nicht gefunden: {path}"
SER_PAST = "Nr. {n}: Der Termin {time} liegt in der Vergangenheit."
SER_OUTDIR = "Ausgabeordner nicht gefunden: {path}"
SER_OUT_EXISTS = "Nr. {n}: Die Ausgabedatei gibt es schon: {path}"
SER_DUPLICATES = "{n} Termin(e) mit mehreren Dateien"
SER_DONE_BEFORE = "{n} Datei(en) schon verschlüsselt, werden übersprungen"
SER_HEADER = "Serie „{name}“: {count} Datei(en), {first} bis {last}"
SER_ROW = "{n:>3}  {time}  {mark}{status}  {output}  ←  {source}"
SER_PINNED = "fest"
SER_STATUS_DONE = "fertig"
SER_STATUS_OPEN = "offen"
SER_ITEM_OK = "Nr. {n}: fertig – {output}"
SER_ITEM_FAIL = "Nr. {n}: FEHLER – {error}"
SER_SUMMARY = "{ok} von {total} verschlüsselt, {failed} fehlgeschlagen, {skipped} übersprungen."
SER_SAVED = "Seriendatei gespeichert: {path}"
SER_EXISTS = ("Die Seriendatei gibt es schon: {path}\n"
              "Ansehen mit „pytlock series show“, verschlüsseln mit „pytlock series run“. "
              "Eine neue Serie braucht einen anderen Dateinamen.")
SER_INIT_MISSING = "Serie nicht angelegt – Quelle(n) nicht gefunden:"
SER_PROGRESS = "Nr. {n}: "
SER_NOT_STARTED = "Nicht gestartet:"
SER_DEFAULT_NAME = "Serie"
REPEAT_NAMES = {"daily": "täglich", "workdays": "werktags", "weekly": "wöchentlich",
                "monthly": "monatlich", "once": "einmalig (alle zum selben Termin)"}
CLI_SERIES = "mehrere Dateien mit Terminen nach einer Regel verschlüsseln"
CLI_SERIES_INIT = "neue Seriendatei anlegen"
CLI_SERIES_SHOW = "Plan einer Serie anzeigen"
CLI_SERIES_RUN = "Serie verschlüsseln (fertige Dateien werden übersprungen)"
CLI_SERIES_FILE = "Seriendatei (.pytlock-serie)"
CLI_SERIES_START = "erster Termin, ISO 8601 in Ortszeit, z. B. 2027-01-12T08:00"
CLI_SERIES_REPEAT = "Wiederholung: daily, workdays, weekly, monthly, once = alle zum selben Termin (Standard: weekly)"
CLI_SERIES_EVERY = "Abstand in Tagen/Werktagen/Wochen/Monaten (Standard: 1)"
CLI_SERIES_OUT = "Ausgabeordner (Standard: Ordner der Seriendatei)"
CLI_SERIES_SOURCES = "Dateien und Ordner in Freigabe-Reihenfolge"
CLI_SERIES_LABEL = "öffentliche Bezeichnung je Datei; {n} = Nummer, {name} = Dateiname ohne Endung (dann vor der Freigabe sichtbar!)"
CLI_SERIES_ALL = "auch schon verschlüsselte Dateien erneut verschlüsseln"
CLI_LABEL = "öffentliche Bezeichnung (unverschlüsselt, vor der Freigabe sichtbar)"
LBL_LABEL = "Bezeichnung:"
LBL_LABEL_HINT = "optional, öffentlich – vor der Freigabe sichtbar, z. B. „Aufgabe 4“"
INFO_LABEL = "Bezeichnung: {label}\n"
WEEKDAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]

# --- Reiter „Serie“ (GUI)
TAB_SERIES = "Serie"
BTN_OPEN = "Öffnen …"
BTN_ADD_FILES = "Dateien …"
BTN_REMOVE = "Entfernen"
BTN_RUN_SERIES = "Serie verschlüsseln"
TIP_UP = "Ausgewählte Datei einen Termin früher"
TIP_DOWN = "Ausgewählte Datei einen Termin später"
SER_LBL_FILE = "Seriendatei:"
SER_LBL_START = "Erster Termin:"
SER_LBL_EVERY = "alle"
SER_LBL_FORMAT = "Ausgabe als:"
SER_LBL_OUTDIR = "Ausgabeordner:"
SER_UNITS = {"daily": "Tag(e)", "workdays": "Werktag(e) (Mo–Fr)", "weekly": "Woche(n)",
             "monthly": "Monat(e)", "once": ""}
SER_LABEL_HINT = "optional, öffentlich, z. B. „Aufgabe {n}“ – {n} = Nummer, {name} = Dateiname; einzeln in der Tabelle änderbar"
SER_COLUMNS = ["Nr.", "Termin", "Datei", "Bezeichnung", "Ausgabe", "Status"]
SER_DROP_HINT = "Dateien hineinziehen · Doppelklick auf einen Termin: einzeln festlegen"
SER_OPENED = "Seriendatei geladen: {path}"
SER_NO_FILE = "Keine Seriendatei angegeben."
SER_FILE_EXISTS_GUI = ("Die Seriendatei gibt es schon: {path} – über „Öffnen …“ laden, um sie "
                       "weiterzuführen, oder einen anderen Namen wählen.")
SER_CHECK_HEAD = "Vor dem Start zu klären:"
SER_STATUS_WAIT = "wartet"
SER_STATUS_RUNNING = "läuft: {phase} {pct} %"
SER_STATUS_FAILED = "Fehler: {error}"

# --- Kalender / Termin festlegen
ICS_SUMMARY = "{name}: Freigabe {items}"
ICS_DESCRIPTION = "Ab jetzt mit pytlock entschlüsselbar:\n{files}"
ICS_SAVED = "Kalender gespeichert: {path} ({n} Termin(e))"
CLI_SERIES_ICS = "Freigabetermine als Kalenderdatei (.ics) speichern"
CLI_ICS_OUT = "Zieldatei (Standard: neben der Seriendatei, Endung .ics)"
BTN_ICS = "Kalender (.ics) …"
BTN_SAVE_AS = "Speichern unter …"
TIP_SAVE_AS = "Wo die Seriendatei gespeichert wird (Standard: Ausgabeordner/Name.pytlock-serie)"
TIP_PIN = "Doppelklick auf den Termin: einzeln festlegen"
PIN_TITLE = "Termin für Nr. {n}"
PIN_TEXT = "„{file}“ wird freigegeben am:"
BTN_PIN = "Festlegen"
BTN_UNPIN = "Regel verwenden"
PIN_DONE = "Nr. {n} ist schon verschlüsselt; ihr Termin lässt sich nicht mehr ändern."
SER_TOO_BIG_HTML = ("Nr. {n}: zu groß für die selbstentschlüsselnde Datei (höchstens {max_mb} MB) – "
                    "„.tlock.html“ abwählen oder die Datei entfernen.")

# --- Einlieferungsbeleg / Serienliste (PDF)
BTN_RECEIPT = "Beleg (PDF) …"
BTN_SERIES_LIST = "Liste (PDF) …"
TIP_RECEIPT = "Einlieferungsbeleg: welche Datei in welchem Container steckt – nur für Sie"
RPT_SAVED = "Gespeichert: {path}"
RPT_RECEIPT_SUFFIX = "-beleg.pdf"
RPT_SERIES_SUFFIX = "-liste.pdf"
RPT_RECEIPT_TITLE = "pytlock – Einlieferungsbeleg"
RPT_RECEIPT_SUB = "Zuordnung zwischen Originaldatei und zeitgesperrtem Container"
RPT_SERIES_TITLE = "pytlock – Serienliste"
RPT_SERIES_SUB = "Zuordnung der Serie „{name}“"
RPT_PRIVATE_HEAD = "Nur für den Ersteller."
RPT_PRIVATE = ("Dieses Blatt nennt Originalnamen und Prüfsummen, die bis zur Freigabe verborgen "
               "bleiben sollen. Nicht zusammen mit den verschlüsselten Dateien weitergeben.")
RPT_H_SOURCE = "Original"
RPT_H_OUTPUT = "Ausgabe"
RPT_H_LOCK = "Zeitschloss"
RPT_H_STAMPS = "Einlieferung (RFC-3161-Zeitstempel)"
RPT_H_ITEMS = "Dateien ({n})"
RPT_LABEL = "Bezeichnung (öffentlich)"
RPT_NAME = "Name"
RPT_PATH = "Pfad"
RPT_KIND = "Art"
RPT_KIND_FILE = "Datei"
RPT_KIND_FOLDER = "Ordner (als ZIP verschlüsselt)"
RPT_SIZE = "Größe"
RPT_PLAIN_SHA = "SHA-256 des Inhalts"
RPT_FOLDER_NOTE = ("Bei Ordnern bezieht sich die Prüfsumme auf das von pytlock erzeugte ZIP; sie "
                   "lässt sich nach dem Entschlüsseln mit pytlock bestätigen.")
RPT_FILE = "Datei"
RPT_FOLDER = "Ordner"
RPT_UNLOCK = "Entschlüsselbar ab"
RPT_ROUND = "drand-Runde"
RPT_CIPHER_SHA = "SHA-256 des Chiffrats"
RPT_COVERS_PAYLOAD = "über das Chiffrat"
RPT_COVERS_COMMIT = "über den Inhalt (gesalzen)"
RPT_VERIFY_HINT = ("Nachweis sind der Container und die darin enthaltenen Zeitstempel, nicht dieses "
                   "Blatt. Prüfen mit „pytlock info <Datei>“ oder ohne pytlock nach der Anleitung "
                   "LIESMICH.txt im Container (openssl ts -verify).")
RPT_SERIES_NAME = "Serie"
RPT_SERIES_FILE = "Seriendatei"
RPT_SERIES_RULE = "Regel"
RPT_FROM = "ab"
RPT_SERIES_COLS = ["Nr.", "Termin", "Bezeichnung", "Original", "Ausgabe", "Status"]
RPT_SERIES_NOTE = ("„fertig“ mit Kurz-Prüfsumme des Chiffrats; die vollständige Zuordnung "
                   "steht in der Seriendatei.")
RPT_FOOT = "Erstellt mit pytlock {version} am {when}"

# --- Kennzeichen / Nummerierung
CLI_PREFIX = ("Kennzeichen, z. B. fi-2026: Ausgabename <kennzeichen>-<nr>-<JJJJMMTT>, "
              "Nummer fortlaufend je Kennzeichen und Ordner")
CLI_START_NUMBER = "erste Nummer der Serie (Standard: nächste freie im Ausgabeordner)"
LBL_PREFIX = "Kennzeichen:"
LBL_PREFIX_HINT = ("optional, z. B. „fi-2026“ – Name wird <kennzeichen>-<nr>-<datum>, "
                   "Nummer fortlaufend")
SER_LBL_START_NO = "ab Nr."

# Kennwort als zweites Schloss
SER_PASSWORD_MISSING = "Diese Serie ist mit Kennwort geschützt – bitte das Kennwort eingeben."
PW_EMPTY = "Das Kennwort darf nicht leer sein."
PW_NO_TTY = "Kennwort nötig: bitte im Terminal starten oder --password-file angeben."
PW_PROMPT = "Kennwort: "
PW_PROMPT_AGAIN = "Kennwort wiederholen: "
PW_MISMATCH = "Die Kennwörter stimmen nicht überein."
PW_HINT_SHOW = "Kennwort-Hinweis: {hint}"
INFO_PASSWORD = "Kennwort: ja (zusätzlich zum Zeitschloss)\n"
INFO_PASSWORD_HINT = "Kennwort: ja, Hinweis: {hint}\n"
CLI_PASSWORD = "zusätzlich mit Kennwort schützen (wird verdeckt abgefragt)"
CLI_PASSWORD_FILE = "Kennwort aus Datei lesen (erste Zeile), statt es abzufragen"
CLI_PASSWORD_HINT = "öffentlicher Kennwort-Hinweis, z. B. „Jahrgang 2026“ (Standard: Kennzeichen)"
CLI_SERIES_PASSWORD = "Serie mit Kennwort schützen (Abfrage erst bei „series run“, nie gespeichert)"
RPT_PASSWORD_STATE = "Kennwort"
RPT_PASSWORD_ON = "zusätzlich mit Kennwort geschützt"
RPT_PASSWORD_HINT = "Hinweis: {hint}"
RPT_PASSWORD = "Kennwort im Klartext"
RPT_CONFIDENTIAL = "STRENG VERTRAULICH – enthält das Kennwort"
PW_ENABLE = "Zusätzlich mit Kennwort schützen"
PW_ENABLE_TIP = "Nach der Freigabe braucht man außerdem das Kennwort. Gut für mehrere Gruppen in einem gemeinsamen Ordner oder Repository."
PW_PLACEHOLDER = "Kennwort"
PW_AGAIN_PLACEHOLDER = "Kennwort wiederholen"
PW_SHOW = "anzeigen"
PW_LBL_HINT = "Öffentlicher Hinweis:"
PW_HINT_PLACEHOLDER = "z. B. Jahrgang 2026 (vor der Freigabe sichtbar)"
PW_HINT_TIP = "Öffentlicher Kennwort-Hinweis – steht unverschlüsselt in der Datei und ist VOR der Freigabe für jeden lesbar: in pytlock unter „Entschlüsseln“, auf der HTML-Seite und in der Kennwortabfrage. Nicht im Dateinamen.\n\nWozu: dem Empfänger sagen, WELCHES Kennwort gilt, z. B. „Jahrgang 2026“. Nie das Kennwort selbst oder einen Teil davon eintragen."
PW_IN_RECEIPT = "Kennwort im Beleg vermerken (Beleg ist dann streng vertraulich)"
PW_IN_RECEIPT_TIP = "Der Beleg bzw. die Serienliste nennt dann das Kennwort in dunkelrot und trägt auf jeder Seite „STRENG VERTRAULICH“."
PW_MISSING_GUI = "Kennwort fehlt."
PW_SHORT = "Kurzes Kennwort – mindestens {n} Zeichen empfohlen."
PW_FORGET = "pytlock speichert das Kennwort nirgends. Ohne Kennwort bleibt die Datei auch nach der Freigabe verschlossen."
PW_ASK_TITLE = "Kennwort"
PW_ASK_WRONG = "Das Kennwort war falsch."
PW_CANCELLED = "Kein Kennwort eingegeben – nichts entschlüsselt."
LBL_TARGET_BIG = "{weekday}, {date} · {time} Uhr"
LBL_TARGET_PAST = "liegt in der Vergangenheit"
TIP_PREFIX = "Kennzeichen – erscheint NUR im Dateinamen der verschlüsselten Datei, z. B. fi-2026-03-20270112.pytlock. Jeder, der den Ordner oder das Repository sieht, sieht es. Im Inhalt der Datei steht es nicht.\n\nWozu: Dateien einer Gruppe (z. B. Jahrgang) erkennen und fortlaufend nummerieren – über Einzeldateien und Serien hinweg. Mit Kennwort wird es als Kennwort-Hinweis vorgeschlagen.\n\nLeer lassen: neutraler Name pytlock-<Datum>-<Zeit>."
TIP_PREFIX_SERIES = "In der Serie: rechts daneben die Startnummer (automatisch die nächste freie)."
TIP_LABEL = "Bezeichnung – steht unverschlüsselt in der Datei und ist schon VOR der Freigabe für jeden lesbar: in pytlock unter „Entschlüsseln“, oben auf der HTML-Seite, im Beleg und bei Serien im Kalender. Nicht im Dateinamen.\n\nWozu: erkennen, was in der Datei steckt, ohne den Inhalt zu verraten – also „Aufgabe 4“, nicht „Lösung: x = 42“. Der Originaldateiname bleibt bis zur Freigabe verborgen."
TIP_LABEL_SERIES = "In der Serie: {n} wird durch die Nummer ersetzt, {name} durch den Dateinamen ohne Endung; jede Zeile lässt sich in der Liste einzeln ändern."
WEEKDAYS_LONG = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
PUB_HEAD = "Vor der Freigabe für jeden sichtbar:"
PUB_FILE = "Dateiname {name}"
PUB_LABEL = "Bezeichnung „{label}“"
PUB_NO_LABEL = "keine Bezeichnung"
PUB_HINT = "Kennwort-Hinweis „{hint}“"
PUB_PW_NO_HINT = "Kennwortschutz (ohne Hinweis)"
PUB_TIME = "Freigabezeitpunkt"
PUB_SIZE = "ungefähre Größe"
PUB_HIDDEN = "Bis zur Freigabe verborgen: Originalname „{name}“ und Inhalt"
PUB_HIDDEN_NONAME = "Bis zur Freigabe verborgen: Originalname und Inhalt"
PUB_HIDDEN_PW = " – danach nur mit Kennwort."
SER_LBL_REPEAT = "Wiederholung:"
SER_LAST_TERM = "{n} Termine, letzter: {last}"
SER_OUT_BOTH = ".pytlock und .tlock.html"
CB_LABEL_IN_NAME = "auch im Dateinamen"
TIP_LABEL_IN_NAME = "Hängt die Bezeichnung an den Dateinamen an, z. B. fi-2026-03-20270112-aufgabe-3.pytlock (klein, ohne Sonderzeichen, höchstens 40 Zeichen). Kein Sicherheitsverlust – die Bezeichnung ist ohnehin öffentlich –, aber im Ordner sofort lesbar. Der Name wird beim Verschlüsseln festgelegt; spätere Änderungen benennen nichts um."
SER_LBL_LABEL_TPL = "Bezeichnung (Vorlage):"
SER_LABEL_INDIVIDUAL = "einzeln vergeben (siehe Tabelle) – eine Eingabe hier überschreibt alle Zeilen"
SER_ASK_OVERWRITE_LABELS = "Die Bezeichnungen sind in der Tabelle einzeln vergeben. Mit der Vorlage alle Zeilen überschreiben?"
CLI_LABEL_IN_NAME = "Bezeichnung auch im Dateinamen (…-<datum>-<bezeichnung>.pytlock)"
BTN_NEW_SERIES = "Neue Serie"
TIP_NEW_SERIES = "Leert Liste, Ergebnisse, Bezeichnungs-Vorlage, Ausgabeordner und Seriendatei-Feld. Kennzeichen, Kennwort, Formate und Wiederholung bleiben. Es werden keine Dateien gelöscht; die bisherige Seriendatei bleibt unverändert."
SER_ASK_NEW = "In der Liste stehen noch {n} unverschlüsselte Einträge. Trotzdem eine neue Serie beginnen?"
SER_NEW_DONE = "Neue Serie: Dateien hinzufügen – der Ausgabeordner folgt der ersten Datei. Kennzeichen und Kennwort sind geblieben."
CB_NAME_AS_LABEL = "aus Dateinamen"
TIP_NAME_AS_LABEL = "Setzt die Vorlage auf {name}: Jede Zeile bekommt den Dateinamen ohne Endung als Bezeichnung (Ordner: Ordnername). Kombinierbar von Hand, z. B. „Aufgabe {n}: {name}“.\n\nAchtung: Die Bezeichnung ist öffentlich – der Originalname ist dann schon VOR der Freigabe für jeden lesbar (in der Datei, auf der HTML-Seite, mit „auch im Dateinamen“ auch im Namen). Nicht verwenden, wenn der Name etwas verrät."
MENU_FILE = "Datei"
ACT_SETTINGS = "Einstellungen …"
SET_TITLE = "Einstellungen"
SET_GRP_ARCHIVE = "Ablage für Belege, Listen, Seriendateien und Kalender"
SET_LBL_ARCHIVE = "Ablageordner:"
SET_ARCHIVE_HINT = "leer = wie bisher neben den Ausgaben"
SET_ARCHIVE_TIP = "Diese Unterlagen nennen Originalnamen und Prüfsummen (Belege auf Wunsch auch das Kennwort) – sie gehören nie neben die Container oder in ein Repository."
SET_BY_PREFIX = "je Kennzeichen ein Unterordner"
SET_ARCHIVE_INFO = "Seriendateien werden dort automatisch nummeriert (z. B. fi-2026-serie-01.pytlock-serie); Liste und Kalender heißen gleich. Belege heißen wie ihr Container."
SET_GRP_PREFIXES = "Kennzeichen"
SET_BIND = "Kennwort an Kennzeichen binden (Prüfwert)"
SET_BIND_TIP = "pytlock merkt sich je Kennzeichen einen Prüfwert (nie das Kennwort) und verweigert das Verschlüsseln, wenn ein anderes Kennwort als bisher benutzt wird."
SET_COLUMNS = ["Kennzeichen", "Hinweis", "Prüfwert", "Prüfung an"]
SET_REMOVE = "Entfernen"
SET_REMOVE_TIP = "Kennzeichen samt Hinweis und Prüfwert aus der Tabelle löschen"
SET_RESET_CHECK = "Prüfwert zurücksetzen"
SET_RESET_CHECK_TIP = "Für ein neues Kennwort: Der Prüfwert wird beim nächsten Lauf mit Kennwort neu angelegt."
SET_PREFIX_INFO = "Einträge entstehen automatisch beim ersten Verschlüsseln mit Kennzeichen. Der Hinweis wird beim Eintippen des Kennzeichens vorgeschlagen. Der Prüfwert ist mit scrypt geschützt wie die Kennwortschicht selbst."
PFX_MISMATCH = "Das Kennwort passt nicht zum Kennzeichen „{prefix}“ – dort wurde bisher ein anderes benutzt. Kennzeichen prüfen oder in den Einstellungen den Prüfwert zurücksetzen (bzw. die Prüfung für dieses Kennzeichen ausschalten)."
PFX_ASK_NO_PW = "Für das Kennzeichen „{prefix}“ ist ein Kennwort hinterlegt (Prüfwert), aber der Kennwortschutz ist aus. Trotzdem ohne Kennwort verschlüsseln?"
PFX_CANCELLED = "Abgebrochen: Kennwortschutz für dieses Kennzeichen einschalten."
PFX_REMEMBERED = "Prüfwert für „{prefix}“ angelegt: Ab jetzt warnt pytlock, wenn für dieses Kennzeichen ein anderes Kennwort benutzt wird."
ARC_RISK_NEAR = "Dieser Ordner enthält die verschlüsselten Dateien oder ihre Quellen ({folder}). Belege, Listen und Seriendateien nennen Originalnamen und Prüfsummen und gehören nicht dorthin."
ARC_RISK_GIT = "Dieser Ordner liegt in einem Git-Repository ({folder}). Belege, Listen und Seriendateien nennen Originalnamen und Prüfsummen und gehören nicht in ein Repository."
ARC_ASK = "Trotzdem hier speichern?"
CLI_NO_PW_CHECK = "Prüfwert des Kennzeichens nicht beachten"
SET_CHECK_YES = "vorhanden"
PFX_NO_PW_CLI = "Für das Kennzeichen „{prefix}“ ist ein Kennwort hinterlegt, aber --password fehlt. Mit --no-password-check trotzdem ohne Kennwort verschlüsseln."

# --- Hilfe-Menü (Über pytlock, Lizenzen, Über Qt) ---
MENU_HELP = "Hilfe"
ACT_ABOUT = "Über pytlock …"
ACT_LICENSES = "Lizenzen von Drittsoftware …"
ACT_ABOUT_QT = "Über Qt …"
ABOUT_TITLE = "Über pytlock"
ABOUT_TEXT = (
    "<h3>pytlock {version}</h3>"
    "<p>Zeitgesperrte Dateiverschlüsselung über drand/tlock mit "
    "RFC-3161-Einlieferungszeitstempel.</p>"
    "<p>Kontakt: {contact}<br>Quellcode: <a href=\"{repo}\">{repo}</a><br>"
    "Lizenz: MIT</p>"
    "<p><small>Verwendet Qt {qt} und Qt for Python (PySide6) {pyside} unter der "
    "GNU Lesser General Public License Version 3 (LGPL-3.0). Qt ist unverändert "
    "und dynamisch eingebunden und kann durch eine eigene Version ersetzt werden. "
    "Vollständiger Quellcode dieser Qt-Version: <a href=\"{src_url}\">{src_url}</a>.</small></p>"
    "<p><small>Lizenztexte aller mitgelieferten Komponenten: "
    "<a href=\"{lic_url}\">{lic_name}</a>, dazu LGPL-3.0.txt und GPL-3.0.txt im "
    "Programmordner; Hilfe → Über Qt.</small></p>"
)
MSG_LICENSES_NOT_OPENED = "Die Lizenzliste ließ sich nicht öffnen:\n{path}"
