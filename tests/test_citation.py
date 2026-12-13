"""CITATION.cff (GitHub „Cite this repository“) und .zenodo.json (Zenodo-DOI)
müssen zueinander und zu pyproject.toml passen – Zenodo liest nur .zenodo.json."""
import json
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
yaml = pytest.importorskip("yaml")


def _load():
    cff = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    zen = json.loads((ROOT / ".zenodo.json").read_text(encoding="utf-8"))
    pyp = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return cff, zen, pyp


def test_citation_files_agree():
    cff, zen, pyp = _load()
    assert cff["cff-version"] == "1.2.0" and cff["type"] == "software"
    assert cff["title"] == zen["title"]
    assert zen["upload_type"] == "software"
    # Autoren: gleiche Personen in gleicher Reihenfolge
    cff_names = [f'{a["family-names"]}, {a["given-names"]}' for a in cff["authors"]]
    assert cff_names == [c["name"] for c in zen["creators"]]
    assert [f'{a["given-names"]} {a["family-names"]}' for a in cff["authors"]] == \
        [a["name"] for a in pyp["project"]["authors"]]
    # ORCID, falls eingetragen, in beiden gleich
    for a, c in zip(cff["authors"], zen["creators"]):
        orcid = a.get("orcid", "").removeprefix("https://orcid.org/")
        assert orcid == c.get("orcid", "")
    # Lizenz wie LICENSE und pyproject
    assert cff["license"] == zen["license"] == pyp["project"]["license"]["text"] == "MIT"
    assert (ROOT / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")
    # gleicher Kurztext, gleiche Schlagwörter
    text = re.sub(r"</?p>", " ", zen["description"])
    assert " ".join(cff["abstract"].split()) == " ".join(text.split())
    assert cff["keywords"] == zen["keywords"]
    assert cff["repository-code"] == "https://github.com/effzett/pytlock"
