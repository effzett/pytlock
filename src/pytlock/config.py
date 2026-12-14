"""Einstellungen. Optional überschreibbar per JSON-Datei ~/.pytlock.json:

    {"relays": ["https://api.drand.sh/"],
     "tsas": [{"name": "DigiCert", "url": "http://timestamp.digicert.com"}],
     "language": "de"}

"language" ("de" oder "en") schreibt die Oberfläche beim Umschalten selbst;
die übrigen Einträge bleiben dabei erhalten.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from .drand import DEFAULT_RELAYS, DrandClient
from .tle import Tle
from .tsa import DEFAULT_TSAS, http_post


def config_path() -> Path:
    return Path(os.environ.get("PYTLOCK_CONFIG", Path.home() / ".pytlock.json"))


@dataclass
class Settings:
    relays: list[str] = field(default_factory=lambda: list(DEFAULT_RELAYS))
    tsas: list[dict] = field(default_factory=lambda: [dict(t) for t in DEFAULT_TSAS])
    post: object = http_post          # austauschbar für Tests
    anchors: list | None = None       # None = gebündelte Anker + certifi
    language: str | None = None       # "de"/"en"; None = Systemsprache
    prefix: str | None = None         # zuletzt benutztes Kennzeichen (Vorschlag)
    label_in_name: bool = False       # Bezeichnung im Dateinamen (zuletzt gewählt)
    archive_dir: str | None = None    # Ablageordner für Belege, Listen, Seriendateien
    archive_by_prefix: bool = True    # dort je Kennzeichen ein Unterordner
    bind_password: bool = True        # Kennwort an Kennzeichen binden (Prüfwert)
    prefixes: dict = field(default_factory=dict)   # kennzeichen -> {hint, check, check_on}

    @classmethod
    def load(cls) -> "Settings":
        s = cls()
        p = config_path()
        if p.is_file():
            data = json.loads(p.read_text(encoding="utf-8"))
            if data.get("relays"):
                s.relays = list(data["relays"])
            if data.get("tsas"):
                s.tsas = [dict(t) for t in data["tsas"]]
            if isinstance(data.get("language"), str):
                s.language = data["language"]
            if isinstance(data.get("prefix"), str):
                s.prefix = data["prefix"]
            if isinstance(data.get("label_in_name"), bool):
                s.label_in_name = data["label_in_name"]
            if isinstance(data.get("archive_dir"), str):
                s.archive_dir = data["archive_dir"] or None
            for key in ("archive_by_prefix", "bind_password"):
                if isinstance(data.get(key), bool):
                    setattr(s, key, data[key])
            if isinstance(data.get("prefixes"), dict):
                s.prefixes = {k: v for k, v in data["prefixes"].items() if isinstance(v, dict)}
        return s

    @staticmethod
    def saved_language() -> str | None:
        """Gespeicherte Sprache, ohne dass eine kaputte Datei den Start verhindert."""
        try:
            data = json.loads(config_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        lang = data.get("language") if isinstance(data, dict) else None
        return lang if isinstance(lang, str) else None

    @staticmethod
    def save_language(code: str) -> None:
        """Schreibt nur "language" und lässt alle anderen Einträge unverändert."""
        Settings.save_value("language", code)

    @staticmethod
    def save_value(key: str, value) -> None:
        """Schreibt einen Eintrag und lässt alle anderen unverändert."""
        p = config_path()
        try:
            data = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
        except ValueError:
            return   # fremde, kaputte Datei nicht überschreiben
        if not isinstance(data, dict):
            return
        data[key] = value
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, p)

    def drand(self) -> DrandClient:
        return DrandClient(self.relays)

    def tle(self) -> Tle:
        return Tle(network=self.relays[0])
