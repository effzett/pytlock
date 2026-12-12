"""Ordner als ZIP-Datenstrom packen und plattformfest wieder auspacken.

Ein Ordner wird vor dem Verschlüsseln zu einem unkomprimierten ZIP
(ZIP64, UTF-8-Namen, "/" als Trenner) mit dem Ordnernamen als oberster
Ebene. Das ZIP entsteht als Datenstrom und läuft direkt in tle; eine
Klartext-Zwischendatei gibt es nicht.

Plattformfestigkeit:
- Packen: Namen werden nach Unicode-NFC normalisiert (macOS liefert oft
  NFD), Symlinks/Junctions und Sonderdateien werden übersprungen,
  Systemmüll (.DS_Store, Thumbs.db, ._*, …) wird weggelassen. Namen, die auf
  einem anderen System Probleme machen, werden als Hinweis gemeldet.
- Auspacken: Jeder Namensbestandteil wird für das Zielsystem bereinigt
  (Windows: <>:"/\\|?* , reservierte Namen wie CON/NUL/COM1, Punkt/Leerzeichen
  am Ende; überall: Steuerzeichen, Längengrenze 255). Kollisionen durch
  Groß-/Kleinschreibung oder Normalisierung werden durch " (2)" usw.
  aufgelöst. "..", absolute Pfade und Symlink-Einträge werden abgewiesen.
  Jede Umbenennung wird gemeldet. Unter Windows werden lange Pfade über das
  Präfix \\\\?\\ geschrieben.
"""
from __future__ import annotations

import os
import queue
import shutil
import stat
import struct
import sys
import threading
import time
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

CHUNK = 1024 * 1024
ARCHIVE_SUFFIX = ".zip"
KIND_FILE = "file"
KIND_FOLDER = "folder"

# Systemdateien, die nicht ins Archiv gehören (Vergleich mit casefold()).
JUNK_FILES = {".ds_store", "thumbs.db", "ehthumbs.db", "desktop.ini", "icon\r",
              ".localized", ".directory"}
JUNK_DIRS = {"__macosx", ".spotlight-v100", ".trashes", ".fseventsd", ".temporaryitems",
             ".documentrevisions-v100", "$recycle.bin", "system volume information"}

WIN_BAD_CHARS = set('<>:"/\\|?*')
WIN_RESERVED = ({"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
                | {f"COM{c}" for c in "123456789¹²³"}
                | {f"LPT{c}" for c in "123456789¹²³"})
MAX_COMPONENT = 255
LONG_PATH_WARN = 240

_UT_EXTRA = 0x5455  # "UT": Extended Timestamp, mtime in UTC


class FolderError(Exception):
    pass


def current_platform() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "darwin"
    return "linux"


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def _fs(p: str | Path) -> str:
    """Pfad für Dateisystemaufrufe. Unter Windows mit \\\\?\\-Präfix, damit auch
    Pfade über 260 Zeichen funktionieren (ohne Registry-Eintrag)."""
    s = str(p)
    if os.name == "nt":
        s = os.path.abspath(s)
        if not s.startswith("\\\\?\\"):
            s = "\\\\?\\UNC\\" + s[2:] if s.startswith("\\\\") else "\\\\?\\" + s
    return s


def _plain(s: str) -> str:
    """Gegenstück zu _fs für Anzeige."""
    if s.startswith("\\\\?\\UNC\\"):
        return "\\\\" + s[8:]
    if s.startswith("\\\\?\\"):
        return s[4:]
    return s


# --------------------------------------------------------------------------
# Namensregeln
# --------------------------------------------------------------------------

def _truncate(name: str, target: str) -> str:
    def too_long(s: str) -> bool:
        if target == "windows":
            return len(s.encode("utf-16-le")) // 2 > MAX_COMPONENT
        return len(s.encode("utf-8")) > MAX_COMPONENT
    if not too_long(name):
        return name
    dot = name.rfind(".")
    suffix = name[dot:] if 0 < dot and len(name) - dot <= 16 else ""
    stem = name[: len(name) - len(suffix)]
    while stem and too_long(stem + suffix):
        stem = stem[:-1]
    return (stem or "_") + suffix


def sanitize_component(name: str, target: str) -> str:
    """Macht einen einzelnen Namensbestandteil auf dem Zielsystem gültig."""
    out = "".join("_" if (ord(ch) < 32 or ch in "/\x7f") else ch for ch in nfc(name))
    if target == "windows":
        out = "".join("_" if ch in WIN_BAD_CHARS else ch for ch in out)
        stripped = out.rstrip(" .")
        if stripped != out:
            out = stripped + "_"
        if out.split(".")[0].rstrip(" ").upper() in WIN_RESERVED:
            out = "_" + out
    if out in ("", ".", ".."):
        out = "_"
    return _truncate(out, target)


def portability_issue(name: str) -> str | None:
    """Grund, warum ein Name nicht auf allen Systemen unverändert ankommt."""
    if any(ord(ch) < 32 or ch == "\x7f" for ch in name):
        return "Steuerzeichen im Namen"
    if any(ch in WIN_BAD_CHARS for ch in name):
        return "unter Windows unzulässiges Zeichen (< > : \" \\ | ? *)"
    if name != name.rstrip(" ."):
        return "Punkt oder Leerzeichen am Ende (unter Windows unzulässig)"
    if name.split(".")[0].rstrip(" ").upper() in WIN_RESERVED:
        return "unter Windows reservierter Name"
    if len(name.encode("utf-8")) > MAX_COMPONENT:
        return "Name länger als 255 Bytes"
    return None


def _case_insensitive(target: str) -> bool:
    return target in ("windows", "darwin")


def _key(name: str, target: str) -> str:
    return nfc(name).casefold() if _case_insensitive(target) else nfc(name)


# --------------------------------------------------------------------------
# Packen
# --------------------------------------------------------------------------

@dataclass
class Entry:
    arcname: str          # mit "/" getrennt, NFC; Ordner enden auf "/"
    path: str             # Pfad für Dateisystemaufrufe
    size: int             # 0 bei Ordnern
    is_dir: bool


@dataclass
class PackPlan:
    root: Path
    top: str
    entries: list[Entry] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)    # mit Grund
    ignored: list[str] = field(default_factory=list)    # Systemdateien
    warnings: list[str] = field(default_factory=list)   # Portabilität

    @property
    def files(self) -> int:
        return sum(1 for e in self.entries if not e.is_dir)

    @property
    def dirs(self) -> int:
        return sum(1 for e in self.entries if e.is_dir) - 1  # ohne oberste Ebene

    @property
    def total_size(self) -> int:
        return sum(e.size for e in self.entries)

    @property
    def estimated_zip_size(self) -> int:
        # Kopf (lokal + zentral), ZIP64-Felder, Datendeskriptor, Zeitstempel
        per_entry = sum(200 + 2 * len(e.arcname.encode("utf-8")) for e in self.entries)
        return self.total_size + per_entry + 200

    @property
    def archive_name(self) -> str:
        return self.top + ARCHIVE_SUFFIX


def _arc_component(name: str) -> tuple[str, bool]:
    """(NFC-Name, war_nicht_dekodierbar). Unter Linux können Dateinamen
    ungültiges UTF-8 enthalten; sie werden mit U+FFFD ersetzt."""
    try:
        name.encode("utf-8")
        return nfc(name), False
    except UnicodeEncodeError:
        fixed = name.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
        return nfc(fixed), True


def scan(root: Path, exclude: list[Path] | tuple[Path, ...] = ()) -> PackPlan:
    """Erfasst den Ordner. Unlesbare Unterordner brechen mit FolderError ab,
    damit kein unvollständiges Archiv entsteht."""
    root = Path(root)
    if not root.is_dir():
        raise FolderError(f"Kein Ordner: {root}")
    top, bad = _arc_component(Path(os.path.abspath(root)).name or "Ordner")
    top = top or "Ordner"
    plan = PackPlan(root=root, top=top)
    if bad:
        plan.warnings.append(f"{top}: Name nicht als UTF-8 lesbar, Zeichen ersetzt")
    excl = [os.path.normcase(os.path.abspath(str(p))) for p in exclude]

    def excluded(p: str) -> bool:
        n = os.path.normcase(os.path.abspath(_plain(p)))
        return any(n == e or n.startswith(e) for e in excl)

    def fail(exc: OSError) -> None:
        raise FolderError(f"Ordner nicht lesbar: {_plain(str(exc.filename or ''))}: "
                          f"{exc.strerror or exc}") from exc

    plan.entries.append(Entry(top + "/", _fs(root), 0, True))
    seen: dict[str, dict[str, str]] = {}   # Elternpfad -> casefold -> Name
    base = _fs(root)
    for dirpath, dirnames, filenames in os.walk(base, topdown=True, onerror=fail,
                                                followlinks=False):
        rel = dirpath[len(base):].strip(os.sep)
        rel_parts = rel.split(os.sep) if rel else []
        arc_parent = "/".join([top] + [_arc_component(p)[0] for p in rel_parts])
        siblings = seen.setdefault(arc_parent, {})
        dirnames.sort(key=lambda s: nfc(s))
        filenames.sort(key=lambda s: nfc(s))
        keep: list[str] = []
        for d in dirnames:
            full = os.path.join(dirpath, d)
            disp = "/".join(rel_parts + [d])
            if d.casefold() in JUNK_DIRS:
                plan.ignored.append(disp + "/")
                continue
            if os.path.islink(full) or (hasattr(os.path, "isjunction") and os.path.isjunction(full)):
                plan.skipped.append(f"{disp}/: Verknüpfung (Symlink/Junction) nicht aufgenommen")
                continue
            if excluded(full):
                continue
            arc, bad = _arc_component(d)
            _note_name(plan, siblings, arc_parent, arc, bad, disp + "/")
            plan.entries.append(Entry(f"{arc_parent}/{arc}/", full, 0, True))
            keep.append(d)
        dirnames[:] = keep
        for f in filenames:
            full = os.path.join(dirpath, f)
            disp = "/".join(rel_parts + [f])
            if f.casefold() in JUNK_FILES or f.startswith("._"):
                plan.ignored.append(disp)
                continue
            if excluded(full):
                continue
            try:
                st = os.lstat(full)
            except OSError as exc:
                raise FolderError(f"Datei nicht lesbar: {disp}: {exc.strerror or exc}") from exc
            if stat.S_ISLNK(st.st_mode):
                plan.skipped.append(f"{disp}: Verknüpfung (Symlink) nicht aufgenommen")
                continue
            if not stat.S_ISREG(st.st_mode):
                plan.skipped.append(f"{disp}: keine normale Datei, nicht aufgenommen")
                continue
            arc, bad = _arc_component(f)
            _note_name(plan, siblings, arc_parent, arc, bad, disp)
            plan.entries.append(Entry(f"{arc_parent}/{arc}", full, st.st_size, False))
    return plan


def _note_name(plan: PackPlan, siblings: dict[str, str], arc_parent: str, arc: str,
               bad: bool, disp: str) -> None:
    if bad:
        plan.warnings.append(f"{disp}: Name nicht als UTF-8 lesbar, Zeichen ersetzt")
    issue = portability_issue(arc)
    if issue:
        plan.warnings.append(f"{disp}: {issue}")
    k = arc.casefold()
    if k in siblings:
        plan.warnings.append(
            f"{disp}: unterscheidet sich von „{siblings[k]}“ nur in Groß-/Kleinschreibung "
            "oder Unicode-Form (wird unter Windows/macOS umbenannt)")
    else:
        siblings[k] = arc
    full = f"{arc_parent}/{arc}"
    if len(full) > LONG_PATH_WARN:
        plan.warnings.append(f"{disp}: sehr langer Pfad ({len(full)} Zeichen)")


def _zipinfo(e: Entry, mtime: float, mode: int) -> zipfile.ZipInfo:
    t = time.localtime(mtime)
    dt = (t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec)
    if dt[0] < 1980:
        dt = (1980, 1, 1, 0, 0, 0)
    elif dt[0] > 2107:
        dt = (2107, 12, 31, 23, 59, 58)
    zi = zipfile.ZipInfo(e.arcname, date_time=dt)
    zi.compress_type = zipfile.ZIP_STORED
    zi.create_system = 3  # Unix: Rechte in external_attr
    if e.is_dir:
        zi.external_attr = (stat.S_IFDIR | 0o755) << 16 | 0x10
    else:
        executable = os.name != "nt" and bool(mode & 0o111)
        zi.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
    if 0 <= mtime < 2 ** 31:
        zi.extra = struct.pack("<HHBl", _UT_EXTRA, 5, 1, int(mtime))
    return zi


def write_zip(plan: PackPlan, out, *, progress: Callable[[int], None] | None = None,
              cancel: threading.Event | None = None) -> int:
    """Schreibt das Archiv in einen (auch nicht spulbaren) Ausgabestrom.
    Liefert die Zahl der Nutzdaten-Bytes."""
    done = 0
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        for e in plan.entries:
            if cancel is not None and cancel.is_set():
                from .tle import Cancelled
                raise Cancelled()
            try:
                st = os.stat(e.path)
            except OSError as exc:
                raise FolderError(f"Nicht lesbar: {_plain(e.path)}: {exc.strerror or exc}") from exc
            zi = _zipinfo(e, st.st_mtime, st.st_mode)
            if e.is_dir:
                zf.writestr(zi, b"")
                continue
            try:
                with open(e.path, "rb") as fin, zf.open(zi, "w", force_zip64=True) as zout:
                    while block := fin.read(CHUNK):
                        zout.write(block)
                        done += len(block)
                        if progress:
                            progress(done)
                        if cancel is not None and cancel.is_set():
                            from .tle import Cancelled
                            raise Cancelled()
            except OSError as exc:
                raise FolderError(f"Nicht lesbar: {_plain(e.path)}: {exc.strerror or exc}") from exc
    return done


class _Stopped(Exception):
    pass


class _QueueWriter:
    """Nicht spulbarer Ausgabestrom (bewusst ohne tell/seek), der Blöcke in
    eine Warteschlange stellt. zipfile schreibt dann Datendeskriptoren."""

    def __init__(self, q: "queue.Queue[bytes | None]", stop: threading.Event):
        self.q = q
        self.stop = stop
        self.buf = bytearray()

    def write(self, b) -> int:
        self.buf += b
        if len(self.buf) >= CHUNK:
            self._push(bytes(self.buf))
            self.buf.clear()
        return len(b)

    def flush(self) -> None:
        pass

    def finish(self) -> None:
        if self.buf:
            self._push(bytes(self.buf))
            self.buf.clear()

    def _push(self, item) -> None:
        while True:
            if self.stop.is_set():
                raise _Stopped()
            try:
                self.q.put(item, timeout=0.2)
                return
            except queue.Full:
                continue


class ZipStream:
    """Lesbarer Datenstrom, der das ZIP eines Ordners in einem Hintergrund-
    thread erzeugt. Fehler beim Packen werden beim Lesen ausgelöst."""

    def __init__(self, plan: PackPlan, cancel: threading.Event | None = None):
        self._q: queue.Queue[bytes | None] = queue.Queue(maxsize=8)
        self._stop = threading.Event()
        self._buf = bytearray()
        self._eof = False
        self._err: BaseException | None = None
        self._plan = plan
        self._cancel = cancel
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _run(self) -> None:
        w = _QueueWriter(self._q, self._stop)
        try:
            write_zip(self._plan, w, cancel=self._cancel)
            w.finish()
        except _Stopped:
            pass
        except BaseException as exc:  # noqa: BLE001
            self._err = exc
        finally:
            try:
                w._push(None)
            except _Stopped:
                pass

    def read(self, n: int = -1) -> bytes:
        while not self._eof and (n < 0 or len(self._buf) < n):
            item = self._q.get()
            if item is None:
                self._eof = True
                if self._err is not None:
                    raise self._err
            else:
                self._buf += item
        if n < 0 or n >= len(self._buf):
            out = bytes(self._buf)
            self._buf.clear()
        else:
            out = bytes(self._buf[:n])
            del self._buf[:n]
        return out

    def close(self) -> None:
        self._stop.set()
        while True:
            try:
                self._q.get_nowait()
            except queue.Empty:
                break
        self._t.join(timeout=5)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def quick_size(root: Path, limit: int) -> int:
    """Summe der Dateigrößen; hört auf, sobald limit überschritten ist."""
    total = 0
    for dirpath, dirnames, filenames in os.walk(_fs(root), followlinks=False):
        for f in filenames:
            try:
                st = os.lstat(os.path.join(dirpath, f))
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode):
                total += st.st_size
                if total > limit:
                    return total
    return total


# --------------------------------------------------------------------------
# Auspacken
# --------------------------------------------------------------------------

@dataclass
class ExtractResult:
    path: Path
    files: int = 0
    dirs: int = 0
    size: int = 0
    renamed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def _split(arcname: str) -> list[str] | None:
    """Zerlegt einen Archivnamen. None bei ".." (Pfad aus dem Ziel heraus).
    Führende "/" und "."-Teile werden verworfen. "\\" ist ein normales
    Zeichen und wird unter Windows später ersetzt."""
    parts = [p for p in arcname.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        return None
    return parts


def _ut_mtime(info: zipfile.ZipInfo) -> float | None:
    extra = info.extra
    i = 0
    while i + 4 <= len(extra):
        hid, ln = struct.unpack("<HH", extra[i:i + 4])
        data = extra[i + 4:i + 4 + ln]
        if hid == _UT_EXTRA and ln >= 5 and data[0] & 1:
            return float(struct.unpack("<l", data[1:5])[0])
        i += 4 + ln
    return None


def _is_symlink_entry(info: zipfile.ZipInfo) -> bool:
    return info.create_system == 3 and stat.S_ISLNK(info.external_attr >> 16)


def _unique_name(name: str, taken: set[str], parent: str, target: str) -> str:
    def free(n: str) -> bool:
        return _key(n, target) not in taken and not os.path.lexists(_fs(os.path.join(parent, n)))
    if free(name):
        return name
    dot = name.rfind(".")
    stem, suffix = (name[:dot], name[dot:]) if dot > 0 else (name, "")
    for i in range(2, 100000):
        cand = _truncate(f"{stem} ({i}){suffix}", target)
        if free(cand):
            return cand
    raise FolderError(f"Kein freier Name für {name}")


class _Mapper:
    def __init__(self, stage: str, target: str):
        self.stage = stage
        self.target = target
        # Rohpfad-Teile -> (Dateisystempfad, neuer relativer Pfad, alter relativer Pfad)
        self.dirs: dict[tuple[str, ...], tuple[str, str, str]] = {(): (stage, "", "")}
        self.taken: dict[str, set[str]] = {}
        self.renamed: list[str] = []
        self.created_dirs = 0

    def child(self, parent: tuple[str, str, str], raw: str) -> tuple[str, str, str]:
        fs_parent, rel_parent, raw_parent = parent
        clean = sanitize_component(raw, self.target)
        taken = self.taken.setdefault(fs_parent, set())
        name = _unique_name(clean, taken, fs_parent, self.target)
        taken.add(_key(name, self.target))
        rel = f"{rel_parent}/{name}" if rel_parent else name
        orig = f"{raw_parent}/{raw}" if raw_parent else raw
        if name != nfc(raw):
            self.renamed.append(f"{orig} → {rel}")
        return os.path.join(fs_parent, name), rel, orig

    def dir(self, comps: list[str]) -> tuple[str, str, str]:
        for i in range(len(comps)):
            key = tuple(comps[: i + 1])
            if key in self.dirs:
                continue
            entry = self.child(self.dirs[key[:-1]], comps[i])
            os.mkdir(entry[0])
            self.created_dirs += 1
            self.dirs[key] = entry
        return self.dirs[tuple(comps)]


def _inside(base: str, p: str) -> bool:
    """Zusatzsicherung: liegt p (nach Auflösen von ".." usw.) unter base?
    Bewusst ohne realpath: Im frischen Zielordner gibt es keine Symlinks, und
    unter Windows liefert realpath bei 8.3-Kurznamen uneinheitliche Pfade."""
    b = os.path.normcase(os.path.abspath(_plain(base)))
    q = os.path.normcase(os.path.abspath(_plain(p)))
    return q.startswith(b.rstrip(os.sep) + os.sep)


def extract(zip_path: Path, out_dir: Path, name: str, *, target: str | None = None,
            progress: Callable[[int, int], None] | None = None,
            cancel: threading.Event | None = None) -> ExtractResult:
    """Packt das Archiv in einen neuen Ordner unterhalb von out_dir aus.
    Vorhandenes wird nie überschrieben. Bei Fehler oder Abbruch bleibt kein
    halber Ordner zurück."""
    from .tle import Cancelled
    target = target or current_platform()
    if os.name == "nt":
        # Auf echtem Windows gelten immer die Windows-Regeln: ":" würde sonst
        # einen NTFS-Datenstrom anlegen, "\\" wäre ein Pfadtrenner.
        target = "windows"
    out_dir = Path(out_dir)
    with zipfile.ZipFile(zip_path) as zf:
        infos = zf.infolist()
        total = sum(i.file_size for i in infos if not i.is_dir())
        try:
            free = shutil.disk_usage(out_dir).free
        except OSError:
            free = None
        if free is not None and total > free:
            raise FolderError(
                f"Zu wenig Speicherplatz im Zielordner: benötigt {total / 1048576:.1f} MB, "
                f"frei {free / 1048576:.1f} MB")

        split = [(_split(i.filename), i) for i in infos]
        firsts = {s[0] for s, _ in split if s}
        strip_top = len(firsts) == 1 and all(s for s, _ in split if s is not None)

        top_name = sanitize_component(name or (firsts.pop() if firsts else "Ordner"), target)
        final = _free_dir(out_dir, top_name, target)
        stage = _free_dir(out_dir, final.name + ".part", target)
        os.mkdir(_fs(stage))
        stage_fs = _fs(stage)
        res = ExtractResult(path=final)
        m = _Mapper(stage_fs, target)
        done = 0
        try:
            for comps, info in split:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                if comps is None:
                    res.skipped.append(f"{info.filename}: Pfad zeigt aus dem Ziel heraus")
                    continue
                if strip_top:
                    comps = comps[1:]
                if _is_symlink_entry(info):
                    res.skipped.append(f"{info.filename}: Verknüpfung (Symlink) nicht angelegt")
                    continue
                if info.is_dir():
                    if comps:
                        m.dir(comps)
                    continue
                if not comps:
                    res.skipped.append(f"{info.filename}: leerer Name")
                    continue
                parent = m.dir(comps[:-1])
                fs, _, _ = m.child(parent, comps[-1])
                if not _inside(stage_fs, fs):
                    res.skipped.append(f"{info.filename}: Pfad zeigt aus dem Ziel heraus")
                    continue
                with zf.open(info) as fin, open(fs, "xb") as fout:
                    while block := fin.read(CHUNK):
                        fout.write(block)
                        done += len(block)
                        if progress:
                            progress(done, total)
                        if cancel is not None and cancel.is_set():
                            raise Cancelled()
                _apply_attrs(fs, info)
                res.files += 1
                res.size += info.file_size
            res.dirs = m.created_dirs
            res.renamed = m.renamed
            os.rename(stage_fs, _fs(final))
        except BaseException:
            shutil.rmtree(stage_fs, ignore_errors=True)
            raise
    return res


def _free_dir(out_dir: Path, name: str, target: str) -> Path:
    cand = out_dir / name
    i = 2
    while os.path.lexists(_fs(cand)):
        cand = out_dir / _truncate(f"{name} ({i})", target)
        i += 1
    return cand


def _apply_attrs(fs: str, info: zipfile.ZipInfo) -> None:
    mtime = _ut_mtime(info)
    if mtime is None:
        try:
            mtime = time.mktime(info.date_time + (0, 0, -1))
        except (OverflowError, ValueError):
            mtime = None
    if mtime is not None:
        try:
            os.utime(fs, (mtime, mtime))
        except OSError:
            pass
    if os.name != "nt" and info.create_system == 3 and (info.external_attr >> 16) & 0o111:
        try:
            st = os.stat(fs)
            os.chmod(fs, st.st_mode | ((st.st_mode & 0o444) >> 2))
        except OSError:
            pass
