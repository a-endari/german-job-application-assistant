"""Shared fixtures.

Every test runs in ``tmp_path``. The real data directory
(``~/Documents/Bewerbungen``) is never read or written: the fixtures copy the
committed example templates, and the fake PDF converters write into tmp dirs
only.
"""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from docx import Document

from bewerbung.applications import create_application
from bewerbung.config import Paths, Profile, load_profile, resolve_home
from bewerbung.util import write_json

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = REPO_ROOT / "examples"
TEMPLATES = EXAMPLES / "templates"
DAY = date(2026, 12, 13)
FIRMA = "Beispiel Medizintechnik GmbH"
TITEL = "Servicetechniker Medizintechnik (m/w/d)"


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """A private data directory with the example profile and templates."""
    root = tmp_path / "Bewerbungen"
    base = root / "00_Base"
    base.mkdir(parents=True)
    shutil.copy(EXAMPLES / "profile.example.json", base / "profile.json")
    for name in ("Anschreiben_Muster.docx", "Lebenslauf_Basis.docx"):
        shutil.copy(TEMPLATES / name, base / name)
    return root


@pytest.fixture
def paths(home: Path) -> Paths:
    return resolve_home(home)


@pytest.fixture
def profile(paths: Paths) -> Profile:
    return load_profile(paths)


@pytest.fixture
def content_example() -> dict:
    return json.loads((EXAMPLES / "content.example.json").read_text(encoding="utf-8"))


def make_application(
    paths: Paths,
    profile: Profile,
    content: dict[str, Any],
    *,
    firma: str = FIRMA,
    titel: str = TITEL,
    day: date = DAY,
) -> Path:
    """Create a real folder from the example templates and write ``content``."""
    folder = create_application(
        paths,
        profile,
        firma=firma,
        titel=titel,
        kennziffer="12345",
        quelle="StepStone",
        day=day,
    )
    write_json(folder / "content.json", content)
    return folder


def make_bare_application(home: Path, year: int, name: str, **meta: Any) -> Path:
    """A folder with only meta.json — enough for listing and lookup tests."""
    folder = home / str(year) / name
    folder.mkdir(parents=True)
    payload = {"nummer": int(name.split(" ")[0]), "firma": "Firma", "titel": "Titel"}
    payload.update(meta)
    write_json(folder / "meta.json", payload)
    return folder


@pytest.fixture
def application(paths: Paths, profile: Profile, content_example: dict) -> Path:
    return make_application(paths, profile, content_example)


def make_document(*paragraphs):
    """Create an in-memory document; each argument becomes one paragraph."""
    document = Document()
    for text in paragraphs:
        document.add_paragraph(text)
    return document


def run_state(paragraph) -> list[tuple[str, bool, bool, float | None]]:
    """(text, bold, italic, size) of every run — formatting fingerprint."""
    state = []
    for run in paragraph.runs:
        size = run.font.size.pt if run.font.size is not None else None
        state.append((run.text, bool(run.bold), bool(run.italic), size))
    return state
