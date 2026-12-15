# pytlock

*Deutsche Fassung: [README.md](README.md)*

Time lock for files: pytlock encrypts a file or a whole folder so that it can
only be decrypted again from a chosen point in time. The time of submission is
proven with RFC 3161 timestamps.

- **Time lock without a local key:** [drand/tlock](https://github.com/drand/tlock)
  via the quicknet network of the League of Entropy. The decryption key does not
  exist anywhere before the target time. The system clock plays no role.
- **Open format:** the `.pytlock` file is a ZIP. Its content can also be
  decrypted without pytlock using `tle`, and the timestamps can be verified with
  `openssl ts -verify` ([docs/FORMAT.md](docs/FORMAT.md), in German).
- **Data-minimal:** encryption and decryption run on your own machine or in
  the browser. Only round numbers (drand) and two hash values (timestamp
  service) go over the network – never content, file name or password. No
  server, no account, no operator.
- **Folders:** a folder is encrypted together with all subfolders as a single
  container. On decryption it is recreated; names that are not allowed on the
  system at hand (e.g. `:` or `CON` on Windows) are adjusted and listed.
  Encrypting on a Mac and decrypting on Windows (or vice versa) works. Decrypting
  briefly needs twice the space (first the ZIP, then the unpacked folder).
- **German and English:** user interface, command line, error messages and the
  self-decrypting page. pytlock starts in the system language (German, otherwise
  English); switch via the menu “Sprache / Language”, on the command line with
  `--lang de|en`. The self-decrypting page follows the recipient's browser
  language.
- **Prefix (from 0.6.0):** optional, e.g. `fi-2026`. Single files and series
  are then named `<prefix>-<no>-<date>`; numbers run consecutively per prefix
  and folder (series 01–12, then single file 13 …). CLI: `--prefix`, for series
  also `--start-number`. Optionally the label goes into the name as well
  (`…-<date>-exercise-3.pytlock`, from 0.7.2, CLI `--label-in-name`).
- **Series:** several files or folders released on regular dates (tab
  “Series”). “New series” (from 0.7.3) clears list and output folder but keeps
  prefix and password – for working class by class. “From file names” (from
  0.7.4) uses each file name as its label (template `{name}`, e.g.
  `Exercise {n}: {name}`); labels are public, so the original name is then
  visible before release.
- **Password as a second lock (from 0.7.0):** optional. After the release the
  password is needed as well – e.g. one password per class when all solutions
  live in one shared repository. Inside age (scrypt), outside tlock; opens
  without pytlock via `tle -d … | age -d`. A public hint (prefilled with the
  prefix) says which password is meant. pytlock never stores the password; the
  receipt contains it only on request (then marked “STRICTLY CONFIDENTIAL”). The
  HTML page asks for it after the release. CLI: `--password` (hidden prompt) or
  `--password-file`, `--password-hint`.
- **Submission receipt (PDF, from 0.5.7):** after encrypting, “Receipt (PDF) …”
  records which original file is in which container – with checksums, release
  time and timestamps. For the creator only; do not pass it on with the files.
  The series tab has “List (PDF) …” for the whole series.
- **Proof of submission:** DigiCert, with FreeTSA as fallback (from 0.5.5;
  reversed before). If a TSA fails, pytlock switches at once and skips it for
  15 minutes. Both the
  ciphertext and a salted plaintext commitment are timestamped.
- **Self-decrypting (optional):** “Self-decrypting file (.tlock.html)” (CLI:
  `--format html`, short `--html`) produces a `.tlock.html` file, either instead
  of the `.pytlock` file or in addition, from the same container (tick both
  boxes, CLI: `--format both`). The recipient opens it in any browser and decrypts it from the
  target time on without pytlock. Both formats are preselected in the GUI (from
  0.5.6); the page knows all public drand relays and asks them in parallel. Up to 20 MB, because the browser keeps the
  whole file in memory; `.pytlock` files have no limit.

Background, design decisions and threat model: [docs/DESIGN.md](docs/DESIGN.md)
(in German).

## Installation (release)

From [Releases](../../releases):

- `pytlock-windows-x64-setup.exe` – Windows 10/11, installer (no admin rights
  needed, Start menu entry, uninstall via “Apps”)
- `pytlock-windows-x64-portable.zip` – Windows 10/11, no installation
- `pytlock-macos-arm64.dmg` – macOS on Apple Silicon
- `pytlock_<version>_amd64.deb` – Debian 12/13, Ubuntu 22.04/24.04 (x86_64):
  `sudo apt install ./pytlock_<version>_amd64.deb`

All packages include the command line (from 0.5.1):
- **Linux:** `pytlock` without arguments starts the GUI, with arguments the
  command line.
- **Windows:** `pytlock-cli.exe` in the program folder
  (`%LOCALAPPDATA%\Programs\pytlock\`).
- **macOS:** `/Applications/pytlock.app/Contents/MacOS/pytlock` with arguments.
  For a short `pytlock` command see
  [packaging/LIESMICH-macOS.txt](packaging/LIESMICH-macOS.txt) (four lines, no sudo).

The programs are **not signed**.
- macOS: macOS 27 does not start non-notarized apps downloaded with a browser
  (provenance attribute `com.apple.provenance`). Download with curl instead, see
  [packaging/LIESMICH-macOS.txt](packaging/LIESMICH-macOS.txt).
- Windows: SmartScreen shows a warning. Continue via “More info” → “Run anyway”.

Encrypting and decrypting need an internet connection.

## Usage

Graphical interface: start pytlock, drop a file or folder into the window,
choose the release time and click “Encrypt with time lock”. To decrypt, drop
the `.pytlock` file into the “Decrypt” tab. Before the target time pytlock shows
the remaining time; afterwards it restores the file or folder.

Command line:

```sh
pytlock encrypt letter.txt --at 2027-01-01T12:00
pytlock encrypt solutions/ --at 7d --html     # whole folder, self-decrypting
pytlock encrypt letter.txt --at 30d --format both   # .pytlock and .tlock.html
pytlock encrypt solution3.pdf --at 7d --label "Exercise 3"   # public label

# Series: release one solution every Tuesday at 8:00
pytlock series init "Course C.pytlock-serie" solutions/*.pdf --start 2027-01-12T08:00 \
        --repeat weekly --label "Exercise {n}" --format both
pytlock series show "Course C.pytlock-serie"   # plan and checks
pytlock series ics  "Course C.pytlock-serie"   # release dates as calendar (Course C.ics)
pytlock series run  "Course C.pytlock-serie"   # encrypt (resumes after interruption)
pytlock info pytlock-20270101-1100Z.pytlock
pytlock decrypt pytlock-20270101-1100Z.pytlock
pytlock --lang en --help
```

The name of a `.pytlock` file can be chosen freely and changed later; the
original name is stored encrypted inside the container. An existing output file
is never overwritten silently (GUI: asks first, CLI: only with `--overwrite`).

A series (GUI tab “Series” from 0.5.2, command line from 0.5.0) encrypts several files for regular dates
(daily, workdays, weekly, monthly, every n-th) or all at one date (“once”);
single dates can be pinned. The
series file `.pytlock-serie` keeps the plan and the mapping source → output;
output names contain number and date. The optional public label is readable
before the release time – leave it empty if that is not wanted. In the GUI,
drag files into the list and choose the rule; the preview shows dates and output
names (equal dates coloured) and progress per row. An existing series can be
opened and continued. Double-click a date to pin it; export the release dates
as a calendar (`.ics`, titles show only series name and label, never the original
file name; CLI: `pytlock series ics`). Format:
[docs/FORMAT.md](docs/FORMAT.md) (German).

## Development

Python 3.12.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Put `tle` (Go reference implementation) into `vendor/tle/`. Neither Go nor
admin rights are required. Verify the official release v1.2.0 against
`checksums.txt`:

```sh
mkdir -p vendor/tle && cd vendor/tle
B=https://github.com/drand/tlock/releases/download/v1.2.0
curl -LO $B/checksums.txt -LO $B/tlock_1.2.0_darwin_arm64.tar.gz
grep darwin_arm64 checksums.txt | shasum -a 256 -c
tar -xzf tlock_1.2.0_darwin_arm64.tar.gz tle LICENSE-MIT LICENSE-APACHE
cd ../..
vendor/tle/tle -m
```

Alternatively with Go: `GOBIN="$PWD/vendor/tle" go install github.com/drand/tlock/cmd/tle@v1.2.0`

Tests:

```sh
pytest           # offline, with a fake tle and a test TSA
pytest -m live   # against the real drand network, real TSAs and the real tle
```

`tle` is looked up in this order: `PYTLOCK_TLE`, app bundle, `vendor/tle/`,
`PATH`.

### Texts and translations

All texts live in `src/pytlock/strings_de.py` and `src/pytlock/strings_en.py`
(same names, same placeholders – `tests/test_i18n.py` checks this). Code uses
`strings.NAME`; `strings.py` looks the name up in the current language. The
self-decrypting page has its own dictionaries (`UI` in
`src/pytlock/data/sfx/template.html`, `MSG` in `sfx-core.js`). To add a language,
add a catalog, register it in `LANGUAGES`/`_CATALOGS` in `strings.py` and extend
both JavaScript dictionaries.

## Release

```sh
git tag v0.4.0 && git push origin v0.4.0
```

GitHub Actions builds `tle` from source, runs unit and live tests, packages with
PyInstaller for macOS arm64 (DMG), Windows x64 (Inno Setup installer and
portable ZIP) and Linux x86_64 (.deb, built on Ubuntu 22.04) and publishes a
release with `SHA256SUMS.txt`. The tag must match `__version__` in
`src/pytlock/__init__.py`, otherwise the build stops.

The Qt version is pinned in `packaging/constraints.txt`. Before the first
release with a new Qt version, run Actions → "Qt-Quellcode bereitstellen" once
with that version (creates the release `qt-src-<version>`); otherwise the
release run stops.

## Settings

Optional in `~/.pytlock.json`:

```json
{
  "relays": ["https://api.drand.sh/", "https://drand.cloudflare.com/"],
  "tsas": [
    {"name": "DigiCert", "url": "http://timestamp.digicert.com"},
    {"name": "FreeTSA", "url": "https://freetsa.org/tsr"}
  ],
  "language": "en"
}
```

The user interface writes `language` (`de` or `en`) itself when you switch; the
other entries are kept.

From 0.8.0 there is also a dialog (File → Settings …, on macOS in the app menu):
- **Storage folder** for receipts, lists, series files and calendars, optionally
  per prefix; series files are numbered there (`fi-2026-serie-01…`). pytlock
  warns if such documents are about to land next to containers, sources or in a
  Git repository.
- **Bind password to prefix:** pytlock keeps the hint and a check value (never
  the password) per prefix and rejects a different password for the same
  prefix. Can be switched off globally or per prefix; CLI
  `--no-password-check`. The environment variable `PYTLOCK_LANG` takes
precedence; without either, the system language applies.

## Citing

Citation metadata is in [CITATION.cff](CITATION.cff) (GitHub: “Cite this
repository”). Releases are archived with a DOI through the Zenodo integration,
which reads [.zenodo.json](.zenodo.json). Both files must agree (checked by
`tests/test_citation.py`).

## License

MIT. Bundled third-party software: [packaging/THIRD_PARTY.txt](packaging/THIRD_PARTY.txt).

The packages contain Qt 6 and PySide6 under the LGPL-3.0 (unmodified,
dynamically linked, replaceable). The complete source code of the bundled Qt
version is published as release
[`qt-src-<version>`](https://github.com/effzett/pytlock/releases?q=qt-src).
License texts: `THIRD_PARTY_LICENSES.txt`, `LGPL-3.0.txt`, `GPL-3.0.txt` in
every package; in the program under Help → About pytlock.
