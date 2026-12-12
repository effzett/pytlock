"""Alle Oberflächentexte (Deutsch). Für eine Übersetzung diese Datei ersetzen."""

APP_TITLE = "pytlock – Zeitschloss für Dateien"
APP_CONTACT = "fz@zenmeister.de"
TAB_ENCRYPT = "Verschlüsseln"
TAB_DECRYPT = "Entschlüsseln"

LBL_SOURCE = "Datei oder Ordner:"
LBL_TARGET = "Entschlüsselbar ab:"
LBL_TARGET_UTC = "entspricht {utc} UTC"
LBL_OUTPUT = "Ausgabe:"
LBL_CONTAINER = "pytlock-Datei:"
LBL_OUTDIR = "Zielordner:"
DROP_HINT = "Datei oder Ordner hierher ziehen oder auswählen"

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
GRP_FORMAT = "Format"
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
