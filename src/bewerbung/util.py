"""Small helpers: JSON I/O, hashing, atomic writes, dates, slugs."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any

from .errors import ContentError

MONTHS_DE = (
    "Januar",
    "Februar",
    "März",
    "April",
    "Mai",
    "Juni",
    "Juli",
    "August",
    "September",
    "Oktober",
    "November",
    "Dezember",
)

_SALUTATION_RE = re.compile(
    r"\((?:m|w|d|f|x|gn)\s*/\s*(?:m|w|d|f|x|gn)(?:\s*/\s*(?:m|w|d|f|x|gn))?\)",
    re.IGNORECASE,
)
_UNSAFE_PATH_CHARS = re.compile(r'[<>:"|?*\\]')


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def read_json(path: Path) -> Any:
    """Read UTF-8 JSON, turning parse errors into readable ContentErrors."""
    path = Path(path)
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ContentError(f"Datei fehlt: {path}") from None
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ContentError(
            f"{path} ist kein gültiges JSON (Zeile {exc.lineno}, Spalte {exc.colno}): {exc.msg}"
        ) from None


def write_json(path: Path, data: Any) -> None:
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    atomic_write_text(Path(path), text)


def atomic_write_text(path: Path, text: str) -> None:
    atomic_write_bytes(Path(path), text.encode("utf-8"))


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Write to a sibling temp file, fsync, then replace atomically.

    A crash or an error during generation therefore never leaves a half-written
    document behind.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def normalize(text: str) -> str:
    """Comparison key: NFC, unified quotes/dashes, collapsed whitespace."""
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text).strip()


def german_long_date(value: date) -> str:
    return f"{value.day}. {MONTHS_DE[value.month - 1]} {value.year}"


def parse_iso_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ContentError(f"Ungültiges Datum {value!r}, erwartet YYYY-MM-DD") from exc


def application_slug(firma: str, titel: str, max_length: int = 80) -> str:
    """Build the ``Firma - Titel`` part of a folder name."""
    titel = _SALUTATION_RE.sub("", titel)
    titel = titel.replace("/", "-").replace(":", " -")
    parts = [part.strip() for part in (firma, titel) if part and part.strip()]
    slug = " - ".join(parts)
    slug = slug.replace("/", "-")
    slug = re.sub(r"\s+", " ", slug).strip(" -.")
    slug = _UNSAFE_PATH_CHARS.sub("", slug)
    slug = re.sub(r"\.{2,}", ".", slug)
    if len(slug) > max_length:
        slug = slug[:max_length].rstrip(" -.")
    return slug


def folder_name(number: int, firma: str, titel: str, day: date) -> str:
    slug = application_slug(firma, titel)
    if not slug:
        raise ContentError("Firma und Titel ergeben keinen verwendbaren Ordnernamen")
    return f"{number:03d} - {slug} - {day.isoformat()}"
