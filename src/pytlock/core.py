"""Verschlüsseln, Prüfen und Entschlüsseln von pytlock-Containern.

Containerformat v1 (Details: docs/FORMAT.md) — ein ZIP (unkomprimiert, ZIP64):

    pytlock.json     öffentliche Metadaten
    payload.age      tlock/age-Chiffrat der Datei (mit `tle -d` entschlüsselbar)
    secret.age       tlock/age-Chiffrat eines kleinen JSON mit Salt,
                     Originaldateiname, Größe und SHA-256 des Klartexts
    payload.tsr      RFC-3161-Antwort über SHA-256(payload.age)
    commitment.tsr   RFC-3161-Antwort über SHA-256(salt || Klartext)
    LIESMICH.txt     Anleitung zur Prüfung ohne pytlock

Warum Salt/Commitment statt SHA-256(Klartext) offen? Bei kurzen oder
erratbaren Inhalten (z. B. "ja"/"nein") könnte jeder mit Zugriff auf den
Container Kandidaten hashen und vergleichen und so das Zeitschloss umgehen.
Das Salt liegt deshalb ebenfalls zeitgesperrt in secret.age.

Format v2 (nur mit Kennwort): payload.age und secret.age enthalten innen eine
age-Kennwortdatei (scrypt), außen das tlock-Chiffrat. Ohne pytlock:
`tle -d payload.age | age -d`. Container ohne Kennwort bleiben Version 1.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import secrets
import tempfile
import threading
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO, Callable

from . import strings as S
from . import __version__
from .drand import ChainInfo, DrandClient, QUICKNET
from .tle import TLE_VERSION, Cancelled, Tle, TooEarly
from . import agepw
from . import folder as foldermod
from . import sfx as sfxmod
from . import tsa as tsamod

FORMAT_NAME = "pytlock"
FORMAT_VERSION = 1
FORMAT_VERSION_PASSWORD = 2         # Container mit Kennwortschicht
PASSWORD_SCHEME = "age-scrypt"
META = "pytlock.json"
PAYLOAD = "payload.age"
SECRET = "secret.age"
PAYLOAD_TSR = "payload.tsr"
COMMIT_TSR = "commitment.tsr"
README = "LIESMICH.txt"

Progress = Callable[[str, int, int], None]  # (phase, done, total)


class PytlockError(Exception):
    pass


class FormatError(PytlockError):
    pass


class TargetInPast(PytlockError):
    pass


class OutputExists(PytlockError):
    pass


class IntegrityError(PytlockError):
    pass


class PasswordRequired(PytlockError):
    """Der Container ist zusätzlich mit Kennwort geschützt; keins angegeben."""
    def __init__(self, hint: str | None = None):
        super().__init__(S.E_PASSWORD_REQUIRED)
        self.hint = hint


class WrongPasswordError(PytlockError):
    def __init__(self, hint: str | None = None):
        super().__init__(S.E_PASSWORD_WRONG)
        self.hint = hint


class NotYet(PytlockError):
    def __init__(self, target_round: int, latest_round: int, unlock_time: datetime,
                 remaining_seconds: int):
        self.target_round = target_round
        self.latest_round = latest_round
        self.unlock_time = unlock_time
        self.remaining_seconds = remaining_seconds
        super().__init__(S.E_NOT_YET.format(seconds=remaining_seconds, round=target_round))


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def html_sibling(path: Path) -> Path:
    """Gleichnamige selbstentschlüsselnde Datei: x.pytlock -> x.tlock.html."""
    name = path.name
    if name.lower().endswith(".pytlock"):
        name = name[: -len(".pytlock")]
    return path.with_name(name + sfxmod.SUFFIX)


def unique_outputs(primary: Path, with_html: bool) -> Path:
    """Wie unique_path, aber so, dass bei with_html auch die gleichnamige
    .tlock.html frei ist – beide Dateien behalten denselben Namen."""
    if not with_html:
        return unique_path(primary)
    if not primary.exists() and not html_sibling(primary).exists():
        return primary
    stem = primary.name[: -len(primary.suffix)] if primary.suffix else primary.name
    for i in range(1, 10000):
        cand = primary.with_name(f"{stem} ({i}){primary.suffix}")
        if not cand.exists() and not html_sibling(cand).exists():
            return cand
    raise PytlockError(S.E_NO_FREE_NAME.format(path=primary))


def default_output_name(target: datetime, self_decrypting: bool = False,
                        label: str | None = None) -> str:
    # bewusst neutral: der Originaldateiname liegt verschlüsselt im Container;
    # die (ohnehin öffentliche) Bezeichnung nur auf Wunsch
    from .naming import label_part
    suffix = sfxmod.SUFFIX if self_decrypting else ".pytlock"
    lp = label_part(label)
    return f"pytlock-{target.astimezone(timezone.utc):%Y%m%d-%H%M}Z{'-' + lp if lp else ''}{suffix}"


def safe_filename(name: str) -> str:
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r'[\x00-\x1f<>:"|?*]', "_", name).strip(" .")
    return name or "entschluesselt.bin"


def unique_path(path: Path) -> Path:
    """Freier Name nach dem Muster "name (1).ext". Doppelte Endungen wie
    ".tlock.html" bleiben zusammen."""
    if not path.exists():
        return path
    name = path.name
    if name.lower().endswith(sfxmod.SUFFIX) and len(name) > len(sfxmod.SUFFIX):
        stem, suffix = name[: -len(sfxmod.SUFFIX)], name[-len(sfxmod.SUFFIX):]
    else:
        stem, suffix = path.stem, path.suffix
    for i in range(1, 10000):
        cand = path.with_name(f"{stem} ({i}){suffix}")
        if not cand.exists():
            return cand
    raise PytlockError(S.E_NO_FREE_NAME.format(path=path))


class _ProgressReader:
    def __init__(self, fh: BinaryIO, cb: Callable[[int], None] | None):
        self.fh = fh
        self.cb = cb
        self.done = 0

    def read(self, n: int = -1) -> bytes:
        b = self.fh.read(n)
        self.done += len(b)
        if self.cb and b:
            self.cb(self.done)
        return b


# --------------------------------------------------------------------------
# Ergebnisse
# --------------------------------------------------------------------------

@dataclass
class StampResult:
    covers: str
    file: str
    tsa_name: str
    tsa_url: str
    info: tsamod.TimestampInfo


@dataclass
class EncryptResult:
    output: Path
    round: int
    unlock_time: datetime
    stamps: list[StampResult]
    kind: str = foldermod.KIND_FILE
    plan: foldermod.PackPlan | None = None   # nur bei Ordnern
    html_output: Path | None = None          # zusätzliche .tlock.html
    # Für den Einlieferungsbeleg (nur beim Ersteller bekannt):
    source: Path | None = None
    name: str = ""                           # Originalname (bei Ordnern: Ordnername)
    plain_sha256: str = ""                   # SHA-256 des Klartext-Datenstroms
    plain_size: int = 0
    payload_sha256: str = ""                 # SHA-256 des Chiffrats (payload.age)
    label: str | None = None
    password_hint: str | None = None
    password: bool = False                   # mit Kennwortschicht

    @property
    def outputs(self) -> list[Path]:
        return [self.output] + ([self.html_output] if self.html_output else [])


@dataclass
class ContainerInfo:
    path: Path
    meta: dict
    round: int
    unlock_time: datetime
    target_time: datetime
    stamps: list[StampResult]
    stamp_errors: list[str] = field(default_factory=list)
    payload_hash_ok: bool | None = None

    @property
    def submission_time(self) -> datetime | None:
        times = [s.info.gen_time for s in self.stamps]
        return min(times) if times else None

    @property
    def password_required(self) -> bool:
        return "password" in self.meta

    @property
    def password_hint(self) -> str | None:
        return (self.meta.get("password") or {}).get("hint") or None


@dataclass
class DecryptResult:
    output: Path
    original_name: str
    size: int
    info: ContainerInfo
    kind: str = foldermod.KIND_FILE
    extracted: foldermod.ExtractResult | None = None   # nur bei Ordnern


# --------------------------------------------------------------------------
# Verschlüsseln
# --------------------------------------------------------------------------

def encrypt_file(src: Path, dst: Path, target: datetime, *,
                 drand: DrandClient, tle: Tle,
                 tsas: list[dict] | None = None,
                 post: tsamod.PostFn = tsamod.http_post,
                 anchors=None,
                 progress: Progress | None = None,
                 cancel: threading.Event | None = None,
                 allow_past: bool = False,
                 self_decrypting: bool = False,
                 overwrite: bool = False,
                 html_copy: Path | None = None,
                 label: str | None = None,
                 notify: Callable[[str], None] | None = None,
                 password: str | None = None,
                 password_hint: str | None = None) -> EncryptResult:
    """Verschlüsselt src (Datei oder Ordner) nach dst. Ein Ordner wird als
    ZIP-Datenstrom verschlüsselt (siehe folder.py). Mit self_decrypting=True
    wird dst eine selbstentschlüsselnde HTML-Datei, die den Container enthält.
    Eine vorhandene Ausgabe wird nur mit overwrite=True ersetzt – sonst
    OutputExists, damit nie still ein früherer Container verloren geht.
    Mit html_copy entsteht aus demselben Container zusätzlich eine
    selbstentschlüsselnde Datei (gleiche Zeitstempel, gleicher Inhalt);
    entweder entstehen beide Dateien oder keine.
    label ist eine optionale öffentliche Bezeichnung (unverschlüsselt in
    pytlock.json, vor der Freigabe sichtbar).
    Mit password bekommen Datei und secret.age innen eine age-Kennwortschicht
    (Format v2). password_hint ist öffentlich (z. B. "Jahrgang 2026"); das
    Kennwort selbst wird nirgends gespeichert."""
    label = (label or "").strip() or None
    password = password or None
    password_hint = ((password_hint or "").strip() or None) if password else None
    pw_kw = {"password": password, "password_hint": password_hint}
    src = Path(src)
    dst = Path(dst)
    try:
        same_file = src.exists() and dst.exists() and os.path.samefile(src, dst)
    except OSError:
        same_file = False
    if same_file or os.path.abspath(src) == os.path.abspath(dst):
        raise PytlockError(S.E_OUTPUT_IS_SOURCE.format(path=dst))   # auch mit overwrite
    if dst.exists() and not dst.is_dir() and not overwrite:
        raise OutputExists(S.E_OUTPUT_EXISTS.format(path=dst))
    if html_copy is not None and not self_decrypting:
        html_copy = Path(html_copy)
        if os.path.abspath(html_copy) in (os.path.abspath(src), os.path.abspath(dst)):
            raise PytlockError(S.E_OUTPUT_IS_SOURCE.format(path=html_copy))
        if html_copy.exists() and (html_copy.is_dir() or not overwrite):
            raise OutputExists(S.E_OUTPUT_EXISTS.format(path=html_copy))
        _check_sfx_size(src)
        res = encrypt_file(src, dst, target, drand=drand, tle=tle, tsas=tsas, post=post,
                           anchors=anchors, progress=progress, cancel=cancel,
                           allow_past=allow_past, overwrite=overwrite, label=label,
                           notify=notify, **pw_kw)
        part = html_copy.with_name(html_copy.name + ".part")
        try:
            sfxmod.wrap(dst, part, pins=sfxmod.default_pins(getattr(drand, "relays", None)))
            os.replace(part, html_copy)
        except BaseException:
            # alles oder nichts: den eben geschriebenen Container wieder entfernen
            part.unlink(missing_ok=True)
            dst.unlink(missing_ok=True)
            raise
        res.html_output = html_copy
        return res
    if self_decrypting:
        _check_sfx_size(src)
        tmp_container = dst.with_name(dst.name + ".container.part")
        try:
            res = encrypt_file(src, tmp_container, target, drand=drand, tle=tle, tsas=tsas,
                               post=post, anchors=anchors, progress=progress, cancel=cancel,
                               allow_past=allow_past, label=label, notify=notify, **pw_kw)
            part = dst.with_name(dst.name + ".part")
            try:
                sfxmod.wrap(tmp_container, part,
                            pins=sfxmod.default_pins(getattr(drand, "relays", None)))
                os.replace(part, dst)
            except BaseException:
                part.unlink(missing_ok=True)
                raise
        finally:
            tmp_container.unlink(missing_ok=True)
        res.output = dst
        return res
    if target.tzinfo is None:
        raise ValueError("Zielzeitpunkt muss zeitzonenbehaftet sein")
    chain: ChainInfo = drand.verify_chain()
    round_no = chain.round_at(target)
    latest = drand.latest_round()
    if round_no <= latest and not allow_past:
        raise TargetInPast(S.E_TARGET_PAST.format(round=round_no, latest=latest))
    unlock_time = chain.round_time(round_no)
    tle.network = drand.active_relay or tle.network
    tle.chain_hash = chain.chain_hash

    if dst.exists() and dst.is_dir():
        raise PytlockError(S.E_OUTPUT_IS_DIR.format(path=dst))
    try:
        same = src.exists() and dst.exists() and os.path.samefile(src, dst)
    except OSError:
        same = False
    if same or os.path.abspath(src) == os.path.abspath(dst):
        raise PytlockError(S.E_OUTPUT_IS_SOURCE.format(path=dst))
    plan: foldermod.PackPlan | None = None
    if src.is_dir():
        try:
            # Ausgabe (und ihre .part-Dateien) nie in das eigene Archiv packen
            plan = foldermod.scan(src, exclude=[dst])
        except foldermod.FolderError as exc:
            raise PytlockError(str(exc)) from exc
        total = plan.estimated_zip_size
        name = plan.archive_name
    elif src.is_file():
        total = src.stat().st_size
        name = src.name
    else:
        raise PytlockError(S.E_NOT_FOUND.format(path=src))
    salt = secrets.token_bytes(32)
    h_plain = hashlib.sha256()
    h_commit = hashlib.sha256(salt)
    h_payload = hashlib.sha256()
    payload_size = 0
    plain_size = 0

    def count(b: bytes) -> None:
        nonlocal payload_size
        payload_size += len(b)

    def count_plain(b: bytes) -> None:
        nonlocal plain_size
        plain_size += len(b)

    part = dst.with_name(dst.name + ".part")
    try:
        with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
            source = (foldermod.ZipStream(plan, cancel) if plan is not None
                      else open(src, "rb"))
            plain_hooks = [h_plain.update, h_commit.update, count_plain]
            if password:
                # innen Kennwort (age/scrypt), außen tlock
                source = agepw.EncryptingReader(source, password, hooks=plain_hooks)
                plain_hooks = []
            with contextlib.closing(source) as fin, \
                    zf.open(PAYLOAD, "w", force_zip64=True) as zout:
                try:
                    tle.run_stream(
                        tle.encrypt_args(round_no, force=allow_past), fin, zout,
                        in_hooks=plain_hooks,
                        out_hooks=[h_payload.update, count],
                        progress=((lambda d: progress("encrypt", min(d, total), total))
                                  if progress else None),
                        cancel=cancel,
                    )
                except foldermod.FolderError as exc:
                    raise PytlockError(str(exc)) from exc
            secret = {
                "version": 1,
                "salt": salt.hex(),
                "filename": name,
                "size": plain_size,
                "sha256": h_plain.hexdigest(),
            }
            if plan is not None:
                # Ältere pytlock-Versionen ignorieren "kind" und liefern das ZIP.
                secret["kind"] = foldermod.KIND_FOLDER
                secret["folder"] = plan.top
            secret_pt = json.dumps(secret).encode("utf-8")
            if password:
                secret_pt = agepw.encrypt_bytes(secret_pt, password)
            secret_ct = tle.encrypt_bytes(secret_pt, round_no, force=allow_past)
            zf.writestr(SECRET, secret_ct)

            if cancel is not None and cancel.is_set():
                raise Cancelled()
            if progress:
                progress("timestamp", 0, 2)
            stamps: list[StampResult] = []
            for i, (covers, fname, digest) in enumerate((
                    ("payload", PAYLOAD_TSR, h_payload.digest()),
                    ("commitment", COMMIT_TSR, h_commit.digest()))):
                der, entry, info = tsamod.request_timestamp(digest, tsas, post=post,
                                                            anchors=anchors, notify=notify)
                zf.writestr(fname, der)
                stamps.append(StampResult(covers, fname, entry["name"], entry["url"], info))
                if progress:
                    progress("timestamp", i + 1, 2)

            meta = {
                "format": FORMAT_NAME,
                "version": FORMAT_VERSION_PASSWORD if password else FORMAT_VERSION,
                "created_by": f"pytlock {__version__}",
                "tle_version": TLE_VERSION,
                **({"label": label} if label else {}),
                **({"password": {"scheme": PASSWORD_SCHEME,
                                 **({"hint": password_hint} if password_hint else {})}}
                   if password else {}),
                "target_time_utc": _iso(target),
                "drand": {
                    "beacon_id": chain.beacon_id,
                    "chain_hash": chain.chain_hash,
                    "scheme": chain.scheme,
                    "genesis_time": chain.genesis_time,
                    "period": chain.period,
                    "round": round_no,
                    "round_time_utc": _iso(unlock_time),
                    "relay": tle.network,
                },
                "payload": {"file": PAYLOAD, "size": payload_size,
                            "sha256": h_payload.hexdigest()},
                "secret": {"file": SECRET},
                "commitment": {"algorithm": "sha256(salt || plaintext)",
                               "sha256": h_commit.hexdigest()},
                "timestamps": [{
                    "covers": s.covers, "file": s.file, "tsa_name": s.tsa_name,
                    "tsa_url": s.tsa_url, "gen_time_utc": _iso(s.info.gen_time),
                    "serial": str(s.info.serial), "tsa_subject": s.info.tsa_subject,
                } for s in stamps],
            }
            zf.writestr(META, json.dumps(meta, indent=2, ensure_ascii=False))
            zf.writestr(README, _readme_text(meta))
        os.replace(part, dst)
    except BaseException:
        try:
            part.unlink()
        except FileNotFoundError:
            pass
        raise
    return EncryptResult(dst, round_no, unlock_time, stamps,
                         kind=foldermod.KIND_FOLDER if plan else foldermod.KIND_FILE,
                         plan=plan, source=Path(os.path.abspath(src)),
                         name=plan.top if plan is not None else src.name,
                         plain_sha256=h_plain.hexdigest(), plain_size=plain_size,
                         payload_sha256=h_payload.hexdigest(), label=label,
                         password=bool(password), password_hint=password_hint)


def _check_sfx_size(src: Path) -> None:
    try:
        if src.is_dir():
            sfxmod.check_size(foldermod.quick_size(src, sfxmod.MAX_SOURCE_SIZE))
        else:
            sfxmod.check_size(src.stat().st_size)
    except sfxmod.SfxError as exc:
        raise PytlockError(str(exc)) from exc


def _readme_text(meta: dict) -> str:
    """Anleitung im Container, immer zweisprachig (Empfänger können eine andere
    Sprache sprechen als der Absender)."""
    d = meta["drand"]
    pw = "password" in meta
    de_dec = ("tle -d payload.age | age -d -o datei      # fragt nach dem Kennwort"
              if pw else "tle -d -o datei payload.age")
    en_dec = ("tle -d payload.age | age -d -o file       # asks for the password"
              if pw else "tle -d -o file payload.age")
    de_sec = ("tle -d secret.age | age -d" if pw else "tle -d secret.age           ")
    hint = (meta.get("password") or {}).get("hint")
    de_pw = (f"\nZusätzlich mit Kennwort geschützt (age-scrypt)"
             f"{f', Hinweis: {hint}' if hint else ''}.\n" if pw else "")
    en_pw = (f"\nAdditionally password-protected (age-scrypt)"
             f"{f', hint: {hint}' if hint else ''}.\n" if pw else "")
    return f"""pytlock-Container (Format {meta['version']}) / pytlock container (format {meta['version']})

Entschlüsselbar ab / Decryptable from: {d['round_time_utc']}
(drand {d['beacon_id']}, Runde / round {d['round']})

=== Deutsch ===
{de_pw}
Prüfung ohne pytlock (nach dem Entpacken dieses ZIP):

1. Datei entschlüsseln (ab der Zielrunde):
     {de_dec}

2. Zeitstempel über das Chiffrat prüfen:
     openssl ts -verify -in payload.tsr -data payload.age -CAfile <TSA-Wurzelzertifikat>

3. Zeitstempel über den Klartext prüfen (Salt aus secret.age):
     {de_sec}   # zeigt JSON mit "salt" (hex)
     (printf '%s' <salt-hex> | xxd -r -p; cat datei) > commit.bin
     openssl ts -verify -in commitment.tsr -data commit.bin -CAfile <TSA-Wurzelzertifikat>

Einlieferungszeit = genTime des Zeitstempels:
     openssl ts -reply -in payload.tsr -text

Ist "kind" in secret.age "folder", ist die entschlüsselte Datei ein ZIP mit dem Ordner.

=== English ===
{en_pw}
Verification without pytlock (after unpacking this ZIP):

1. Decrypt the file (from the target round on):
     {en_dec}

2. Verify the timestamp over the ciphertext:
     openssl ts -verify -in payload.tsr -data payload.age -CAfile <TSA-root-certificate>

3. Verify the timestamp over the plaintext (salt from secret.age):
     {de_sec}   # shows JSON with "salt" (hex)
     (printf '%s' <salt-hex> | xxd -r -p; cat file) > commit.bin
     openssl ts -verify -in commitment.tsr -data commit.bin -CAfile <TSA-root-certificate>

Submission time = genTime of the timestamp:
     openssl ts -reply -in payload.tsr -text

If "kind" in secret.age is "folder", the decrypted file is a ZIP containing the folder.
"""


# --------------------------------------------------------------------------
# Prüfen
# --------------------------------------------------------------------------

class _OwnedZip(zipfile.ZipFile):
    """ZipFile über einer temporären Datei, die beim Schließen mit verschwindet."""

    def __init__(self, fh: BinaryIO):
        super().__init__(fh, "r")
        self._owned = fh

    def close(self) -> None:
        try:
            super().close()
        finally:
            self._owned.close()


def _open(path: Path) -> zipfile.ZipFile:
    try:
        if sfxmod.is_sfx(path):
            tmp = tempfile.TemporaryFile()
            try:
                sfxmod.extract(path, tmp)
                tmp.seek(0)
                zf = _OwnedZip(tmp)
            except BaseException:
                tmp.close()
                raise
        else:
            zf = zipfile.ZipFile(path, "r")
    except sfxmod.SfxError as exc:
        raise FormatError(str(exc)) from exc
    except (zipfile.BadZipFile, OSError) as exc:
        raise FormatError(S.E_NOT_CONTAINER.format(detail=exc)) from exc
    names = set(zf.namelist())
    missing = {META, PAYLOAD, SECRET} - names
    if missing:
        zf.close()
        raise FormatError(S.E_INCOMPLETE.format(missing=", ".join(sorted(missing))))
    return zf


def read_meta(zf: zipfile.ZipFile) -> dict:
    try:
        meta = json.loads(zf.read(META).decode("utf-8"))
    except ValueError as exc:
        raise FormatError(S.E_META_UNREADABLE.format(detail=exc)) from exc
    if meta.get("format") != FORMAT_NAME:
        raise FormatError(S.E_NO_META)
    version = meta.get("version")
    if version not in (FORMAT_VERSION, FORMAT_VERSION_PASSWORD):
        raise FormatError(S.E_VERSION.format(version=version))
    has_pw = isinstance(meta.get("password"), dict)
    if (version == FORMAT_VERSION_PASSWORD) != has_pw or \
            (has_pw and meta["password"].get("scheme") != PASSWORD_SCHEME):
        raise FormatError(S.E_VERSION.format(version=version))
    if meta["drand"]["chain_hash"] != QUICKNET.chain_hash:
        raise FormatError(S.E_CHAIN)
    return meta


def inspect(path: Path, *, anchors=None, check_payload_hash: bool = True,
            progress: Progress | None = None,
            cancel: threading.Event | None = None) -> ContainerInfo:
    path = Path(path)
    with _open(path) as zf:
        meta = read_meta(zf)
        round_no = int(meta["drand"]["round"])
        payload_ok = None
        if check_payload_hash:
            h = hashlib.sha256()
            total = zf.getinfo(PAYLOAD).file_size
            with zf.open(PAYLOAD) as fh:
                r = _ProgressReader(fh, (lambda d: progress("hash", d, total)) if progress else None)
                while block := r.read(1024 * 1024):
                    h.update(block)
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
            payload_ok = h.hexdigest() == meta["payload"]["sha256"]
        stamps: list[StampResult] = []
        errors: list[str] = []
        digests = {
            "payload": bytes.fromhex(meta["payload"]["sha256"]),
            "commitment": bytes.fromhex(meta["commitment"]["sha256"]),
        }
        for ts in meta.get("timestamps", []):
            try:
                der = zf.read(ts["file"])
                info = tsamod.verify_response(der, digests[ts["covers"]], anchors=anchors,
                                              require_chain=False)
                stamps.append(StampResult(ts["covers"], ts["file"], ts.get("tsa_name", ""),
                                          ts.get("tsa_url", ""), info))
            except (KeyError, tsamod.TsaError) as exc:
                errors.append(f"{ts.get('file', '?')}: {exc}")
    return ContainerInfo(
        path=path, meta=meta, round=round_no,
        unlock_time=QUICKNET.round_time(round_no),
        target_time=_parse_iso(meta["target_time_utc"]),
        stamps=stamps, stamp_errors=errors, payload_hash_ok=payload_ok,
    )


def check_ready(info: ContainerInfo, drand: DrandClient) -> int:
    """Wirft NotYet, wenn die Zielrunde laut drand noch nicht erreicht ist.
    Die lokale Uhr wird dafür nicht verwendet."""
    latest = drand.latest_round()
    if latest < info.round:
        remaining = (info.round - latest) * QUICKNET.period
        raise NotYet(info.round, latest, info.unlock_time, remaining)
    return latest


# --------------------------------------------------------------------------
# Entschlüsseln
# --------------------------------------------------------------------------

def decrypt_file(path: Path, out_dir: Path, *, drand: DrandClient, tle: Tle,
                 anchors=None, progress: Progress | None = None,
                 cancel: threading.Event | None = None,
                 password: str | None = None) -> DecryptResult:
    """Ist der Container mit Kennwort geschützt, wirft die Funktion ohne
    Kennwort PasswordRequired (erst wenn die Zielrunde erreicht ist) und bei
    falschem Kennwort WrongPasswordError – beides vor dem Schreiben."""
    path = Path(path)
    out_dir = Path(out_dir)
    info = inspect(path, anchors=anchors, check_payload_hash=False)
    drand.verify_chain()
    check_ready(info, drand)
    tle.network = drand.active_relay or tle.network
    tle.chain_hash = info.meta["drand"]["chain_hash"]
    if info.password_required and not password:
        raise PasswordRequired(info.password_hint)

    with _open(path) as zf:
        try:
            raw = tle.decrypt_bytes(zf.read(SECRET))
            if info.password_required:
                try:
                    raw = agepw.decrypt_bytes(raw, password)
                except agepw.WrongPassword:
                    raise WrongPasswordError(info.password_hint) from None
                except agepw.AgeError as exc:
                    raise IntegrityError(S.E_SECRET.format(detail=exc)) from exc
            secret = json.loads(raw.decode("utf-8"))
            salt = bytes.fromhex(secret["salt"])
        except TooEarly:
            check_ready(info, drand)
            raise
        except (ValueError, KeyError) as exc:
            raise IntegrityError(S.E_SECRET.format(detail=exc)) from exc

        original = safe_filename(secret.get("filename", ""))
        is_folder = secret.get("kind") == foldermod.KIND_FOLDER
        if is_folder:
            # Erst das ZIP (unsichtbar, neben dem Ziel), dann auspacken.
            fd, tmp = tempfile.mkstemp(dir=out_dir, prefix=".pytlock-", suffix=".zip.part")
            os.close(fd)
            part = Path(tmp)
            target = part
        else:
            target = unique_path(out_dir / original)
            part = target.with_name(target.name + ".part")
        h_payload = hashlib.sha256()
        h_plain = hashlib.sha256()
        h_commit = hashlib.sha256(salt)
        size = 0

        def count(b: bytes) -> None:
            nonlocal size
            size += len(b)

        total = zf.getinfo(PAYLOAD).file_size
        try:
            with zf.open(PAYLOAD) as fin, open(part, "wb") as fout:
                plain_hooks = [h_plain.update, h_commit.update, count]
                sink = fout
                if info.password_required:
                    sink = agepw.DecryptingWriter(fout, password, hooks=plain_hooks)
                    plain_hooks = []
                try:
                    tle.run_stream(
                        tle.decrypt_args(), fin, sink,
                        in_hooks=[h_payload.update],
                        out_hooks=plain_hooks,
                        progress=(lambda d: progress("decrypt", d, total)) if progress else None,
                        cancel=cancel,
                    )
                    if sink is not fout:
                        sink.close()
                except agepw.WrongPassword:
                    raise WrongPasswordError(info.password_hint) from None
                except agepw.AgeError as exc:
                    raise IntegrityError(S.E_PAYLOAD_PW.format(detail=exc)) from exc
            if h_payload.hexdigest() != info.meta["payload"]["sha256"]:
                raise IntegrityError(S.E_HASH_PAYLOAD)
            if h_plain.hexdigest() != secret.get("sha256"):
                raise IntegrityError(S.E_HASH_PLAIN)
            if h_commit.hexdigest() != info.meta["commitment"]["sha256"]:
                raise IntegrityError(S.E_COMMIT)
            if not is_folder:
                os.replace(part, target)
        except BaseException:
            try:
                part.unlink()
            except FileNotFoundError:
                pass
            raise
    info.payload_hash_ok = True
    if not is_folder:
        return DecryptResult(target, original, size, info)
    return _unpack_folder(part, out_dir, secret, original, size, info, progress, cancel)


def _unpack_folder(part: Path, out_dir: Path, secret: dict, original: str, size: int,
                   info: ContainerInfo, progress: Progress | None,
                   cancel: threading.Event | None) -> DecryptResult:
    """Packt das geprüfte ZIP aus. Scheitert das (z. B. Platte voll), bleibt
    das entschlüsselte ZIP unter seinem Originalnamen erhalten."""
    name = secret.get("folder") or Path(original).stem
    try:
        res = foldermod.extract(
            part, out_dir, name,
            progress=(lambda d, t: progress("extract", d, t)) if progress else None,
            cancel=cancel)
    except Cancelled:
        part.unlink(missing_ok=True)
        raise
    except (foldermod.FolderError, zipfile.BadZipFile, OSError) as exc:
        keep = unique_path(out_dir / original)
        try:
            os.replace(part, keep)
        except OSError:
            part.unlink(missing_ok=True)
            raise PytlockError(S.E_EXTRACT.format(detail=exc)) from exc
        raise PytlockError(S.E_EXTRACT_KEPT.format(detail=exc, path=keep)) from exc
    part.unlink(missing_ok=True)
    return DecryptResult(res.path, res.path.name, size, info,
                         kind=foldermod.KIND_FOLDER, extracted=res)
