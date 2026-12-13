"""Where the data lives and what the user's profile says.

Paths are resolved at call time (never at import time) so tests and the
``--home`` flag can point the tool at a temporary directory.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import ConfigError
from .util import read_json

DEFAULT_HOME = "~/Documents/Bewerbungen"
BASE_DIRNAME = "00_Base"
PROFILE_FILENAME = "profile.json"
PROFILE_MD_FILENAME = "profile.md"

REQUIRED_PROFILE_KEYS = ("anschreiben_datei", "lebenslauf_datei")
OPTIONAL_PROFILE_DEFAULTS: dict[str, str] = {
    "name": "",
    "stadt": "",
    "email": "",
    "telefon": "",
}


@dataclass(frozen=True)
class Paths:
    """Resolved data locations."""

    home: Path

    @property
    def base(self) -> Path:
        return self.home / BASE_DIRNAME

    @property
    def profile_path(self) -> Path:
        return self.base / PROFILE_FILENAME

    @property
    def profile_md_path(self) -> Path:
        return self.base / PROFILE_MD_FILENAME

    @property
    def years(self) -> list[Path]:
        if not self.home.is_dir():
            return []
        return sorted(
            entry
            for entry in self.home.iterdir()
            if entry.is_dir() and len(entry.name) == 4 and entry.name.isdigit()
        )


def resolve_home(home: str | os.PathLike[str] | None = None) -> Paths:
    """Argument wins over ``BEWERBUNG_HOME``, which wins over the default."""
    raw = str(home) if home is not None else os.environ.get("BEWERBUNG_HOME", DEFAULT_HOME)
    return Paths(Path(raw).expanduser().resolve())


@dataclass
class Profile:
    """Validated profile.json plus the optional Markdown profile.

    ``data`` keeps every JSON key, including keys the document generator does
    not use, so no candidate information is silently discarded. ``markdown``
    is the raw text of ``profile.md``; it is context for the assistant, not an
    input to document rendering.
    """

    data: dict[str, Any]
    path: Path
    extra: dict[str, Any] = field(default_factory=dict)
    markdown: str = ""
    markdown_path: Path | None = None

    @property
    def anschreiben_datei(self) -> str:
        return self.data["anschreiben_datei"]

    @property
    def lebenslauf_datei(self) -> str:
        return self.data["lebenslauf_datei"]

    @property
    def stadt(self) -> str:
        return self.data.get("stadt", "")

    @property
    def name(self) -> str:
        return self.data.get("name", "")

    @property
    def email(self) -> str:
        return self.data.get("email", "")

    def template_name(self, doc_key: str) -> str:
        if doc_key == "anschreiben":
            return self.anschreiben_datei
        if doc_key == "lebenslauf":
            return self.lebenslauf_datei
        raise KeyError(doc_key)


def load_profile(paths: Paths) -> Profile:
    path = paths.profile_path
    if not path.exists():
        raise ConfigError(
            f"profile.json fehlt: {path}\n"
            f"Vorlage: examples/profile.example.json — kopiere sie nach {paths.base} "
            "und passe sie an."
        )

    data = read_json(path)
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: erwartet wird ein JSON-Objekt")

    missing = [key for key in REQUIRED_PROFILE_KEYS if not str(data.get(key, "")).strip()]
    if missing:
        raise ConfigError(f"{path}: Pflichtfelder fehlen oder sind leer: {', '.join(missing)}")

    for key, default in OPTIONAL_PROFILE_DEFAULTS.items():
        data.setdefault(key, default)

    markdown_path = paths.profile_md_path
    markdown = ""
    loaded_markdown_path: Path | None = None
    if markdown_path.exists():
        try:
            markdown = markdown_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise ConfigError(f"{markdown_path} konnte nicht gelesen werden: {exc}") from None
        loaded_markdown_path = markdown_path

    return Profile(
        data=data,
        path=path,
        markdown=markdown,
        markdown_path=loaded_markdown_path,
    )


def front_matter_keys(markdown: str) -> list[str]:
    """Top-level keys of a simple YAML front matter block, without PyYAML.

    Used by ``bewerbung profile`` to prove the Markdown file was read. Only
    top-level ``key:`` lines between the first two ``---`` markers count;
    values and nested structures are ignored.
    """
    lines = markdown.splitlines()
    if not lines or lines[0].strip() != "---":
        return []
    keys: list[str] = []
    for line in lines[1:]:
        if line.strip() == "---":
            return keys
        if not line.strip() or line[0].isspace() or line.lstrip().startswith(("#", "-")):
            continue
        key, separator, _ = line.partition(":")
        if separator:
            keys.append(key.strip())
    return []


def template_path(paths: Paths, profile: Profile, doc_key: str) -> Path:
    """Absolute path of a master template; the file must exist."""
    name = profile.template_name(doc_key)
    candidate = Path(name)
    path = candidate if candidate.is_absolute() else paths.base / candidate
    if not path.exists():
        raise ConfigError(
            f"Vorlage für {doc_key} nicht gefunden: {path}\n"
            f"Prüfe '{doc_key}_datei' in {profile.path.name}."
        )
    return path
