"""English texts. Every name must also exist in strings_de.py
(tests/test_i18n.py checks names and placeholders)."""

APP_TITLE = "pytlock – time lock for files"
APP_CONTACT = "fz@zenmeister.de"
TAB_ENCRYPT = "Encrypt"
TAB_DECRYPT = "Decrypt"

LBL_SOURCE = "File or folder:"
LBL_TARGET = "Decryptable from:"
LBL_TARGET_UTC = "binding: drand round {round} · {utc} UTC"
LBL_OUTPUT = "Output:"
LBL_CONTAINER = "pytlock file:"
LBL_OUTDIR = "Target folder:"
DROP_HINT = "Drop a file or folder here, or choose one"
DROP_HINT_CONTAINER = "Drop a pytlock file here, or choose one"

BTN_CHOOSE = "Choose …"
BTN_CHOOSE_FILE = "File …"
BTN_CHOOSE_DIR = "Folder …"
BTN_ENCRYPT = "Encrypt with time lock"
BTN_DECRYPT = "Decrypt"
BTN_CHECK = "Check"
BTN_CANCEL = "Cancel"

PH_ENCRYPT = "Encrypting …"
PH_DECRYPT = "Decrypting …"
PH_TIMESTAMP = "Fetching timestamps …"
PH_HASH = "Checking ciphertext …"
PH_EXTRACT = "Unpacking …"
PH_CONNECT = "Connecting to drand …"

MSG_DONE_ENCRYPT = (
    "Done.\n\nFile: {output}\nDecryptable from: {unlock} (drand round {round})\n"
    "Submission confirmed: {submitted} ({tsa})"
)
GRP_FORMAT = "Output as (one or both)"
LBL_ALSO = "also: {path}"
MSG_ALSO = "\nAlso: {path}"
RB_PYTLOCK = "pytlock file (.pytlock)"
DESC_PYTLOCK = (
    "For recipients who have pytlock. No size limit; timestamps fully verifiable."
)
RB_SFX = "Self-decrypting file (.tlock.html)"
DESC_SFX = (
    "Opens in any browser – the recipient does not need pytlock. At most {max_mb} MB, "
    "because the browser keeps the whole file in memory while decrypting."
)
LBL_SFX_TOO_BIG = (
    "Not possible: the file is {size_mb} MB, at most {max_mb} MB are allowed "
    "(the browser would have to keep it entirely in memory). A pytlock file has "
    "no size limit."
)
LBL_SFX_TOO_BIG_DIR = (
    "Not possible: the folder contains more than {max_mb} MB (the browser would have to "
    "keep everything in memory). A pytlock file has no size limit."
)
MSG_DONE_SFX = (
    "\n\nFrom the target time on, the file can be opened and decrypted in any "
    "browser – even without pytlock."
)
FILTER_PYTLOCK = "pytlock (*.pytlock)"
FILTER_SFX = "Self-decrypting (*.tlock.html)"
FILTER_OPEN = "pytlock (*.pytlock *.tlock.html);;All files (*)"
MSG_DONE_DECRYPT = "Decrypted to:\n{output}\n\nSize: {size} bytes"
MSG_DONE_DECRYPT_DIR = (
    "Decrypted to:\n{output}\n\n{files} files in {dirs} subfolders, {size} bytes"
)
MSG_FOLDER_CONTENT = "\nContent: folder “{name}” with {files} files in {dirs} subfolders"
MSG_RENAMED = (
    "\n\nRenamed because the name is not allowed on this system or would occur "
    "twice ({n}):\n{items}"
)
MSG_SKIPPED = "\n\nNot included ({n}):\n{items}"
MSG_IGNORED = "\n\nSystem files left out (e.g. .DS_Store, Thumbs.db): {n}"
MSG_PORTABILITY = (
    "\n\nNote – these names will be adjusted when decrypting on another "
    "system ({n}):\n{items}"
)
MORE_ITEMS = "… and {n} more"


def fmt_items(items: list[str], limit: int = 15) -> str:
    lines = [f"  {x}" for x in items[:limit]]
    if len(items) > limit:
        lines.append("  " + MORE_ITEMS.format(n=len(items) - limit))
    return "\n".join(lines)


MSG_NOT_YET = (
    "Still locked.\n\nDecryptable from {unlock}.\n"
    "Time remaining according to the drand network: {remaining}"
)
MSG_TARGET_PAST = "The chosen time lies in the past."
MSG_NO_NETWORK = (
    "No connection.\n\nEncrypting (timestamps, drand) and decrypting "
    "need an internet connection.\n\nDetails: {detail}"
)
MSG_TSA = (
    "Could not obtain a timestamp.\n\nDetails: {detail}"
)
MSG_NO_TLE = "The helper program “tle” is missing.\n\n{detail}"
MSG_ERROR = "Error:\n\n{detail}"
ASK_QUIT_RUNNING = (
    "An operation is still running.\n\nCancel it and quit pytlock? Partly written "
    "output files are removed; the original stays unchanged."
)
MSG_QUIT_WAIT = (
    "The operation is being cancelled. It is still waiting (e.g. for a network "
    "response); pytlock will close as soon as it has finished."
)
STATUS_READY = "Ready"
STATUS_BUSY = "Running: {phase}"
MSG_CANCELLED = "Cancelled. No output file was created."
MSG_SOURCE_WARNING = (
    "Note: the original (file or folder) is left unchanged. If it must not be readable "
    "before the target time, you have to remove it yourself – on SSDs, in APFS snapshots "
    "and in backups this cannot be done reliably."
)

INFO_TEMPLATE = (
    "Decryptable from: {unlock}  (drand round {round})\n"
    "Submitted: {submitted}\n"
    "Timestamps: {stamps}\n"
    "Ciphertext unchanged: {payload_ok}"
)
STAMP_OK = "{covers}: {time} ({tsa}, chain {chain})"
CHAIN_OK = "verified"
CHAIN_NOK = "not verified"
YES = "yes"
NO = "NO"
UNKNOWN = "–"


def fmt_duration(seconds: int) -> str:
    d, rem = divmod(int(seconds), 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    parts = []
    if d:
        parts.append(f"{d} day{'s' if d != 1 else ''}")
    if h or d:
        parts.append(f"{h} h")
    if m or h or d:
        parts.append(f"{m} min")
    parts.append(f"{s} s")
    return " ".join(parts)


# --- Language ------------------------------------------------------------------
MENU_LANGUAGE = "Sprache / Language"
MSG_LANGUAGE_BUSY = "The language can be changed as soon as the running operation has finished."
DEFAULT_FOLDER_NAME = "Folder"

# --- Command line --------------------------------------------------------------
CLI_ENCRYPT = "encrypt a file or folder with a time lock"
CLI_FILE_OR_DIR = "file or folder"
CLI_AT = "target time: ISO 8601 (e.g. 2027-01-01T12:00) or duration (30m, 12h, 7d)"
CLI_HTML = "short for --format html"
CLI_FORMAT = ("output: pytlock (default), html (self-decrypting, opens in a browser) "
              "or both (both from the same container)")
CLI_DECRYPT = "decrypt a pytlock file (.pytlock or .tlock.html)"
CLI_DIR = "target folder (default: next to the input)"
CLI_INFO = "show metadata and timestamps"
CLI_LANG = "language of the output (de or en; default: setting or system language)"
CLI_WARNING = "Warning:"

# --- Error messages: container -------------------------------------------------
E_NOT_YET = "{seconds} s left until round {round}"
E_NO_FREE_NAME = "No free file name for {path}"
E_TARGET_PAST = ("According to drand, the target time lies in the past "
                 "(round {round} ≤ current round {latest}).")
E_NOT_FOUND = "Not found: {path}"
E_NO_SOURCE = "No file or folder selected."
E_NO_OUTPUT = "No output file given."
E_NOT_ABSOLUTE = "Please give a full path; the easiest way is “Choose …”: {path}"
E_OUTPUT_IS_DIR = "The output is a folder, a file name is expected: {path}"
E_OUTPUT_IS_SOURCE = "The output must not be the source itself, or the original would be overwritten: {path}"
E_OUTDIR_MISSING = "Target folder not found: {path}"
E_OUTPUT_EXISTS = "The output file already exists and will not be overwritten: {path}"
ASK_OVERWRITE = ("The output file already exists:\n{path}\n\nOverwrite it? Its current "
                 "content will be lost.")
CLI_OVERWRITE = "overwrite an existing output file (otherwise stop)"
E_NOT_CONTAINER = "Not a pytlock file: {detail}"
E_INCOMPLETE = "Container incomplete, missing: {missing}"
E_META_UNREADABLE = "Metadata unreadable: {detail}"
E_NO_META = "No pytlock metadata"
E_VERSION = "Format version {version} is not supported"
E_CHAIN = "Unknown drand network (chain hash differs)"
E_PASSWORD_REQUIRED = "This file is additionally protected with a password."
E_PASSWORD_WRONG = "The password is wrong."
E_PAYLOAD_PW = "Password layer damaged: {detail}"
E_SECRET = "secret.age is damaged: {detail}"
E_HASH_PAYLOAD = "SHA-256 of the ciphertext differs from the metadata"
E_HASH_PLAIN = "SHA-256 of the plaintext differs"
E_COMMIT = "Commitment does not match the plaintext"
E_EXTRACT = "Unpacking failed: {detail}"
E_EXTRACT_KEPT = ("Unpacking failed: {detail}\n\nThe decrypted archive has been "
                  "kept: {path}")

# --- Error messages and notes: folders -------------------------------------------
P_CONTROL = "control character in name"
P_WIN_CHARS = 'character not allowed on Windows (< > : " \\ | ? *)'
P_TRAILING = "dot or space at the end (not allowed on Windows)"
P_RESERVED = "reserved name on Windows"
P_TOO_LONG = "name longer than 255 bytes"
P_ISSUE = "{path}: {issue}"
P_BAD_UTF8 = "{path}: name is not valid UTF-8, characters replaced"
P_CASE = ("{path}: differs from “{other}” only in upper/lower case "
          "or Unicode form (will be renamed on Windows/macOS)")
P_LONG_PATH = "{path}: very long path ({n} characters)"
F_NOT_DIR = "Not a folder: {path}"
F_DIR_UNREADABLE = "Folder not readable: {path}: {detail}"
F_FILE_UNREADABLE = "File not readable: {path}: {detail}"
F_UNREADABLE = "Not readable: {path}: {detail}"
F_SKIP_LINKDIR = "{path}/: link (symlink/junction) not included"
F_SKIP_LINK = "{path}: link (symlink) not included"
F_SKIP_SPECIAL = "{path}: not a regular file, not included"
F_NO_FREE_NAME = "No free name for {name}"
F_NO_SPACE = ("Not enough space in the target folder: {need:.1f} MB needed, "
              "{free:.1f} MB free")
F_OUTSIDE = "{path}: path points outside the target"
F_LINK_NOT_CREATED = "{path}: link (symlink) not created"
F_EMPTY_NAME = "{path}: empty name"
F_RENAMED = "{old} → {new}"

# --- Error messages: timestamps (RFC 3161) ---------------------------------------
T_DIGEST = "SHA-256 digest expected"
T_NONE_VALID = "No TSA returned a valid timestamp: {errors}"
T_RETRY = "{tsa} does not answer ({reason}) – trying again …"
T_NEXT = "{prev} is failing ({reason}) – using {tsa}"
T_HTTP = "server error HTTP {code} {reason}"
T_TIMEOUT = "no answer after {seconds} s"
T_HASH_UNSUPPORTED = "Unsupported hash: {name}"
T_NO_CERT = "TSA signing certificate not included in the token"
T_KEYTYPE = "Unsupported TSA key type"
T_SIG = "CMS signature invalid"
T_NOT_TSR = "Response is not an RFC 3161 TimeStampResp: {detail}"
T_REFUSED = "TSA refused: {status} {text}"
T_NOT_SIGNED = "Token is not CMS SignedData"
T_NO_TSTINFO = "Token contains no TSTInfo"
T_NOT_SHA256 = "TSA did not stamp SHA-256"
T_IMPRINT = "Stamped hash does not match the data"
T_NONCE = "Nonce does not match"
T_CTYPE = "content-type attribute missing or wrong"
T_MSGDIGEST = "messageDigest does not match the TSTInfo"
T_ESSV2 = "signingCertificateV2 does not match the TSA certificate"
T_ESS = "signingCertificate does not match the TSA certificate"
T_NO_EKU = "TSA certificate has no timeStamping EKU"
T_EKU_CRIT = "timeStamping EKU is not marked critical"
T_VALIDITY = "TSA certificate was not valid at the time of stamping"
T_NO_ANCHOR = "TSA certificate chain does not lead to a trust anchor"
T_CHAIN_UNVERIFIED = "Certificate chain not verified"

# --- Error messages: self-decrypting file, drand, tle -----------------------------
X_TOO_BIG = ("The file is too large for a self-decrypting HTML file "
             "({size_mb:.1f} MB, at most {max_mb} MB). The browser would have to keep it "
             "entirely in memory. Please choose the format “pytlock file (.pytlock)”; it "
             "has no size limit.")
X_SCRIPT = "{name} contains '</script' and cannot be embedded"
X_NOT_SFX = "Not a self-decrypting pytlock file"
X_NO_CONTAINER = "No embedded container found"
X_INCOMPLETE = "Embedded container incomplete"
X_EMPTY = "Embedded container is empty"
D_NO_RELAY = "No drand relay reachable: {errors}"
D_MISMATCH = "drand info differs for {key}: {got} != {want}"
D_UNEXPECTED = "Unexpected response from drand: {detail}"
L_NOT_FOUND = ("The program 'tle' was not found. Install it with: "
               "go install github.com/drand/tlock/cmd/tle@{version} "
               "or set PYTLOCK_TLE to its path.")
L_START = "tle could not be started: {detail}"
L_EXIT = "tle exited with code {code}: {msg}"

# --- Series ----------------------------------------------------------------------
SER_BAD_FILE = "Not a pytlock series file: {detail}"
SER_VERSION = "Series file version {version} is not supported"
SER_BAD_RULE = "Unknown repetition: {repeat} (allowed: daily, workdays, weekly, monthly, once)"
SER_BAD_EVERY = "The interval must be at least 1: {every}"
SER_EMPTY = "The series contains no files."
SER_MISSING = "No. {n}: source not found: {path}"
SER_PAST = "No. {n}: the date {time} lies in the past."
SER_OUTDIR = "Output folder not found: {path}"
SER_OUT_EXISTS = "No. {n}: the output file already exists: {path}"
SER_DUPLICATES = "{n} date(s) with several files"
SER_DONE_BEFORE = "{n} file(s) already encrypted, will be skipped"
SER_HEADER = "Series “{name}”: {count} file(s), {first} to {last}"
SER_ROW = "{n:>3}  {time}  {mark}{status}  {output}  ←  {source}"
SER_PINNED = "fixed"
SER_STATUS_DONE = "done"
SER_STATUS_OPEN = "open"
SER_ITEM_OK = "No. {n}: done – {output}"
SER_ITEM_FAIL = "No. {n}: ERROR – {error}"
SER_SUMMARY = "{ok} of {total} encrypted, {failed} failed, {skipped} skipped."
SER_SAVED = "Series file saved: {path}"
SER_EXISTS = ("The series file already exists: {path}\n"
              "View it with “pytlock series show”, encrypt with “pytlock series run”. "
              "A new series needs a different file name.")
SER_INIT_MISSING = "Series not created – source(s) not found:"
SER_PROGRESS = "No. {n}: "
SER_NOT_STARTED = "Not started:"
SER_DEFAULT_NAME = "Series"
REPEAT_NAMES = {"daily": "daily", "workdays": "workdays", "weekly": "weekly",
                "monthly": "monthly", "once": "once (all at the same date)"}
CLI_SERIES = "encrypt several files with dates following a rule"
CLI_SERIES_INIT = "create a new series file"
CLI_SERIES_SHOW = "show the plan of a series"
CLI_SERIES_RUN = "encrypt a series (finished files are skipped)"
CLI_SERIES_FILE = "series file (.pytlock-serie)"
CLI_SERIES_START = "first date, ISO 8601 in local time, e.g. 2027-01-12T08:00"
CLI_SERIES_REPEAT = "repetition: daily, workdays, weekly, monthly, once = all at the same date (default: weekly)"
CLI_SERIES_EVERY = "interval in days/workdays/weeks/months (default: 1)"
CLI_SERIES_OUT = "output folder (default: folder of the series file)"
CLI_SERIES_SOURCES = "files and folders in release order"
CLI_SERIES_LABEL = "public label per file; {n} = number, {name} = file name without extension (then visible before release!)"
CLI_SERIES_ALL = "encrypt already finished files again"
CLI_LABEL = "public label (not encrypted, visible before the release)"
LBL_LABEL = "Label:"
LBL_LABEL_HINT = "optional, public – visible before the release, e.g. “Exercise 4”"
INFO_LABEL = "Label: {label}\n"
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# --- "Series" tab (GUI)
TAB_SERIES = "Series"
BTN_OPEN = "Open …"
BTN_ADD_FILES = "Files …"
BTN_REMOVE = "Remove"
BTN_RUN_SERIES = "Encrypt series"
TIP_UP = "Move the selected file one date earlier"
TIP_DOWN = "Move the selected file one date later"
SER_LBL_FILE = "Series file:"
SER_LBL_START = "First date:"
SER_LBL_EVERY = "every"
SER_LBL_FORMAT = "Output as:"
SER_LBL_OUTDIR = "Output folder:"
SER_UNITS = {"daily": "day(s)", "workdays": "workday(s) (Mon–Fri)", "weekly": "week(s)",
             "monthly": "month(s)", "once": ""}
SER_LABEL_HINT = "optional, public, e.g. “Exercise {n}” – {n} = number, {name} = file name; editable per row in the table"
SER_COLUMNS = ["No.", "Date", "File", "Label", "Output", "Status"]
SER_DROP_HINT = "Drag files in · double-click a date to pin it"
SER_OPENED = "Series file loaded: {path}"
SER_NO_FILE = "No series file given."
SER_FILE_EXISTS_GUI = ("The series file already exists: {path} – load it with “Open …” to "
                       "continue it, or choose a different name.")
SER_CHECK_HEAD = "To resolve before starting:"
SER_STATUS_WAIT = "waiting"
SER_STATUS_RUNNING = "running: {phase} {pct} %"
SER_STATUS_FAILED = "Error: {error}"

# --- Calendar / pin a date
ICS_SUMMARY = "{name}: release {items}"
ICS_DESCRIPTION = "Can now be decrypted with pytlock:\n{files}"
ICS_SAVED = "Calendar saved: {path} ({n} event(s))"
CLI_SERIES_ICS = "save the release dates as a calendar file (.ics)"
CLI_ICS_OUT = "target file (default: next to the series file, extension .ics)"
BTN_ICS = "Calendar (.ics) …"
BTN_SAVE_AS = "Save as …"
TIP_SAVE_AS = "Where the series file is saved (default: output folder/name.pytlock-serie)"
TIP_PIN = "Double-click the date to pin it individually"
PIN_TITLE = "Date for No. {n}"
PIN_TEXT = "“{file}” is released at:"
BTN_PIN = "Pin"
BTN_UNPIN = "Use rule"
PIN_DONE = "No. {n} is already encrypted; its date can no longer be changed."
SER_TOO_BIG_HTML = ("No. {n}: too large for the self-decrypting file (at most {max_mb} MB) – "
                    "untick “.tlock.html” or remove the file.")

# --- Receipt / series list (PDF)
BTN_RECEIPT = "Receipt (PDF) …"
BTN_SERIES_LIST = "List (PDF) …"
TIP_RECEIPT = "Receipt: which file is in which container – for you only"
RPT_SAVED = "Saved: {path}"
RPT_RECEIPT_SUFFIX = "-receipt.pdf"
RPT_SERIES_SUFFIX = "-list.pdf"
RPT_RECEIPT_TITLE = "pytlock – submission receipt"
RPT_RECEIPT_SUB = "Mapping between original file and time-locked container"
RPT_SERIES_TITLE = "pytlock – series list"
RPT_SERIES_SUB = "Mapping of the series “{name}”"
RPT_PRIVATE_HEAD = "For the creator only."
RPT_PRIVATE = ("This sheet lists original names and checksums that are meant to stay hidden until "
               "release. Do not pass it on together with the encrypted files.")
RPT_H_SOURCE = "Original"
RPT_H_OUTPUT = "Output"
RPT_H_LOCK = "Time lock"
RPT_H_STAMPS = "Submission (RFC 3161 timestamps)"
RPT_H_ITEMS = "Files ({n})"
RPT_LABEL = "Label (public)"
RPT_NAME = "Name"
RPT_PATH = "Path"
RPT_KIND = "Type"
RPT_KIND_FILE = "File"
RPT_KIND_FOLDER = "Folder (encrypted as ZIP)"
RPT_SIZE = "Size"
RPT_PLAIN_SHA = "SHA-256 of the content"
RPT_FOLDER_NOTE = ("For folders the checksum refers to the ZIP created by pytlock; it can be "
                   "confirmed with pytlock after decryption.")
RPT_FILE = "File"
RPT_FOLDER = "Folder"
RPT_UNLOCK = "Decryptable from"
RPT_ROUND = "drand round"
RPT_CIPHER_SHA = "SHA-256 of the ciphertext"
RPT_COVERS_PAYLOAD = "over the ciphertext"
RPT_COVERS_COMMIT = "over the content (salted)"
RPT_VERIFY_HINT = ("The proof is the container and the timestamps inside it, not this sheet. "
                   "Verify with “pytlock info <file>” or without pytlock following LIESMICH.txt "
                   "in the container (openssl ts -verify).")
RPT_SERIES_NAME = "Series"
RPT_SERIES_FILE = "Series file"
RPT_SERIES_RULE = "Rule"
RPT_FROM = "from"
RPT_SERIES_COLS = ["No.", "Date", "Label", "Original", "Output", "Status"]
RPT_SERIES_NOTE = ("“done” with a short checksum of the ciphertext; the full mapping is in the "
                   "series file.")
RPT_FOOT = "Created with pytlock {version} on {when}"

# --- Prefix / numbering
CLI_PREFIX = ("prefix, e.g. fi-2026: output name <prefix>-<no>-<YYYYMMDD>, numbers run "
              "consecutively per prefix and folder")
CLI_START_NUMBER = "first number of the series (default: next free one in the output folder)"
LBL_PREFIX = "Prefix:"
LBL_PREFIX_HINT = ("optional, e.g. “fi-2026” – name becomes <prefix>-<no>-<date>, "
                   "numbers run consecutively")
SER_LBL_START_NO = "from no."

# Kennwort als zweites Schloss
SER_PASSWORD_MISSING = "This series is password-protected – please enter the password."
PW_EMPTY = "The password must not be empty."
PW_NO_TTY = "Password needed: run in a terminal or use --password-file."
PW_PROMPT = "Password: "
PW_PROMPT_AGAIN = "Repeat password: "
PW_MISMATCH = "The passwords do not match."
PW_HINT_SHOW = "Password hint: {hint}"
INFO_PASSWORD = "Password: yes (in addition to the time lock)\n"
INFO_PASSWORD_HINT = "Password: yes, hint: {hint}\n"
CLI_PASSWORD = "additionally protect with a password (asked for without echo)"
CLI_PASSWORD_FILE = "read the password from a file (first line) instead of asking"
CLI_PASSWORD_HINT = "public password hint, e.g. “Class of 2026” (default: prefix)"
CLI_SERIES_PASSWORD = "protect the series with a password (asked at “series run”, never stored)"
RPT_PASSWORD_STATE = "Password"
RPT_PASSWORD_ON = "additionally password-protected"
RPT_PASSWORD_HINT = "hint: {hint}"
RPT_PASSWORD = "Password in clear text"
RPT_CONFIDENTIAL = "STRICTLY CONFIDENTIAL – contains the password"
PW_ENABLE = "Additionally protect with a password"
PW_ENABLE_TIP = "After the release the password is needed as well. Useful for several groups sharing one folder or repository."
PW_PLACEHOLDER = "Password"
PW_AGAIN_PLACEHOLDER = "Repeat password"
PW_SHOW = "show"
PW_LBL_HINT = "Public hint:"
PW_HINT_PLACEHOLDER = "e.g. Class of 2026 (visible before the release)"
PW_HINT_TIP = "Public password hint – stored unencrypted in the file and readable by anyone BEFORE the release: in pytlock under “Decrypt”, on the HTML page and in the password prompt. Not in the file name.\n\nPurpose: tell the recipient WHICH password applies, e.g. “Class of 2026”. Never enter the password itself or part of it."
PW_IN_RECEIPT = "Note the password in the receipt (the receipt is then strictly confidential)"
PW_IN_RECEIPT_TIP = "The receipt or series list then shows the password in dark red and carries “STRICTLY CONFIDENTIAL” on every page."
PW_MISSING_GUI = "Password missing."
PW_SHORT = "Short password – at least {n} characters recommended."
PW_FORGET = "pytlock does not store the password anywhere. Without it the file stays locked even after the release."
PW_ASK_TITLE = "Password"
PW_ASK_WRONG = "The password was wrong."
PW_CANCELLED = "No password entered – nothing decrypted."
LBL_TARGET_BIG = "{weekday}, {date} · {time}"
LBL_TARGET_PAST = "is in the past"
TIP_PREFIX = "Prefix – appears ONLY in the file name of the encrypted file, e.g. fi-2026-03-20270112.pytlock. Anyone who sees the folder or repository sees it. It is not stored inside the file.\n\nPurpose: recognise files of one group (e.g. a class) and number them consecutively – across single files and series. With a password it is suggested as the password hint.\n\nLeave empty: neutral name pytlock-<date>-<time>."
TIP_PREFIX_SERIES = "In a series: the start number is right next to it (automatically the next free one)."
TIP_LABEL = "Label – stored unencrypted in the file and readable by anyone BEFORE the release: in pytlock under “Decrypt”, at the top of the HTML page, in the receipt and, for series, in the calendar. Not in the file name.\n\nPurpose: tell what is inside without revealing the content – “Exercise 4”, not “Solution: x = 42”. The original file name stays hidden until the release."
TIP_LABEL_SERIES = "In a series: {n} is replaced by the number, {name} by the file name without extension; each row can be changed individually in the list."
WEEKDAYS_LONG = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
PUB_HEAD = "Visible to anyone before the release:"
PUB_FILE = "file name {name}"
PUB_LABEL = "label “{label}”"
PUB_NO_LABEL = "no label"
PUB_HINT = "password hint “{hint}”"
PUB_PW_NO_HINT = "password protection (no hint)"
PUB_TIME = "release time"
PUB_SIZE = "approximate size"
PUB_HIDDEN = "Hidden until the release: original name “{name}” and content"
PUB_HIDDEN_NONAME = "Hidden until the release: original name and content"
PUB_HIDDEN_PW = " – afterwards only with the password."
SER_LBL_REPEAT = "Repeat:"
SER_LAST_TERM = "{n} dates, last: {last}"
SER_OUT_BOTH = ".pytlock and .tlock.html"
CB_LABEL_IN_NAME = "also in file name"
TIP_LABEL_IN_NAME = "Appends the label to the file name, e.g. fi-2026-03-20270112-exercise-3.pytlock (lower case, no special characters, at most 40 characters). No loss of security – the label is public anyway – but readable at a glance in the folder. The name is fixed when encrypting; later changes rename nothing."
SER_LBL_LABEL_TPL = "Label (template):"
SER_LABEL_INDIVIDUAL = "set individually (see table) – typing here overwrites all rows"
SER_ASK_OVERWRITE_LABELS = "The labels have been set individually in the table. Overwrite all rows with the template?"
CLI_LABEL_IN_NAME = "also put the label into the file name (…-<date>-<label>.pytlock)"
BTN_NEW_SERIES = "New series"
TIP_NEW_SERIES = "Clears list, results, label template, output folder and series file field. Prefix, password, formats and repetition stay. No files are deleted; the previous series file stays unchanged."
SER_ASK_NEW = "The list still has {n} entries that are not encrypted. Start a new series anyway?"
SER_NEW_DONE = "New series: add files – the output folder follows the first file. Prefix and password were kept."
CB_NAME_AS_LABEL = "from file names"
TIP_NAME_AS_LABEL = "Sets the template to {name}: each row gets the file name without extension as its label (folders: folder name). Can be combined by hand, e.g. “Exercise {n}: {name}”.\n\nNote: the label is public – the original name is then readable by anyone BEFORE the release (in the file, on the HTML page, with “also in file name” in the name too). Do not use it if the name gives something away."
MENU_FILE = "File"
ACT_SETTINGS = "Settings …"
SET_TITLE = "Settings"
SET_GRP_ARCHIVE = "Storage for receipts, lists, series files and calendars"
SET_LBL_ARCHIVE = "Storage folder:"
SET_ARCHIVE_HINT = "empty = as before, next to the outputs"
SET_ARCHIVE_TIP = "These documents name original files and checksums (receipts optionally even the password) – they never belong next to the containers or into a repository."
SET_BY_PREFIX = "one subfolder per prefix"
SET_ARCHIVE_INFO = "Series files are numbered automatically there (e.g. fi-2026-serie-01.pytlock-serie); list and calendar share the name. Receipts are named after their container."
SET_GRP_PREFIXES = "Prefixes"
SET_BIND = "Bind password to prefix (check value)"
SET_BIND_TIP = "pytlock keeps a check value per prefix (never the password) and refuses to encrypt if a different password than before is used."
SET_COLUMNS = ["Prefix", "Hint", "Check value", "Check on"]
SET_REMOVE = "Remove"
SET_REMOVE_TIP = "Delete the prefix with its hint and check value"
SET_RESET_CHECK = "Reset check value"
SET_RESET_CHECK_TIP = "For a new password: the check value is created again on the next run with a password."
SET_PREFIX_INFO = "Entries are created automatically the first time you encrypt with a prefix. The hint is suggested when you type the prefix. The check value is protected with scrypt like the password layer itself."
PFX_MISMATCH = "The password does not match the prefix “{prefix}” – a different one was used there before. Check the prefix, or reset the check value in the settings (or switch the check off for this prefix)."
PFX_ASK_NO_PW = "A password is registered for the prefix “{prefix}” (check value), but password protection is off. Encrypt without a password anyway?"
PFX_CANCELLED = "Cancelled: switch on password protection for this prefix."
PFX_REMEMBERED = "Check value for “{prefix}” created: from now on pytlock warns if a different password is used for this prefix."
ARC_RISK_NEAR = "This folder contains the encrypted files or their sources ({folder}). Receipts, lists and series files name original files and checksums and do not belong there."
ARC_RISK_GIT = "This folder is inside a Git repository ({folder}). Receipts, lists and series files name original files and checksums and do not belong into a repository."
ARC_ASK = "Save here anyway?"
CLI_NO_PW_CHECK = "ignore the prefix's check value"
SET_CHECK_YES = "present"
PFX_NO_PW_CLI = "A password is registered for the prefix “{prefix}”, but --password is missing. Use --no-password-check to encrypt without a password anyway."

# --- Help menu (about pytlock, licenses, about Qt) ---
MENU_HELP = "Help"
ACT_ABOUT = "About pytlock …"
ACT_LICENSES = "Third-party licenses …"
ACT_ABOUT_QT = "About Qt …"
ABOUT_TITLE = "About pytlock"
ABOUT_TEXT = (
    "<h3>pytlock {version}</h3>"
    "<p>Time-locked file encryption via drand/tlock with an RFC 3161 "
    "submission timestamp.</p>"
    "<p>Contact: {contact}<br>Source code: <a href=\"{repo}\">{repo}</a><br>"
    "License: MIT</p>"
    "<p><small>Uses Qt {qt} and Qt for Python (PySide6) {pyside} under the "
    "GNU Lesser General Public License version 3 (LGPL-3.0). Qt is unmodified "
    "and dynamically linked and can be replaced with your own version. "
    "Complete source code of this Qt version: <a href=\"{src_url}\">{src_url}</a>.</small></p>"
    "<p><small>License texts of all bundled components: "
    "<a href=\"{lic_url}\">{lic_name}</a>, plus LGPL-3.0.txt and GPL-3.0.txt in the "
    "program folder; Help → About Qt.</small></p>"
)
MSG_LICENSES_NOT_OPENED = "Could not open the license list:\n{path}"
