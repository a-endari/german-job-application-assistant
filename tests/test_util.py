"""util.py: JSON I/O, hashing, atomics, slugs, dates."""

from __future__ import annotations

from datetime import date

import pytest

from bewerbung.errors import ContentError
from bewerbung.util import (
    application_slug,
    atomic_write_bytes,
    folder_name,
    german_long_date,
    normalize,
    parse_iso_date,
    read_json,
    sha256_bytes,
    sha256_file,
    write_json,
)


def test_read_json_missing_file(tmp_path):
    with pytest.raises(ContentError, match="Datei fehlt"):
        read_json(tmp_path / "nope.json")


def test_read_json_invalid_json(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{nope", encoding="utf-8")
    with pytest.raises(ContentError, match="kein gültiges JSON"):
        read_json(path)


def test_write_json_roundtrip_unicode(tmp_path):
    path = tmp_path / "data.json"
    write_json(path, {"straße": "Musterstraße", "ä": [1, 2]})
    raw = path.read_text(encoding="utf-8")
    assert "Musterstraße" in raw
    assert read_json(path) == {"straße": "Musterstraße", "ä": [1, 2]}


def test_atomic_write_leaves_no_temp_file(tmp_path):
    target = tmp_path / "file.txt"
    atomic_write_bytes(target, b"hello")
    assert target.read_bytes() == b"hello"
    assert [entry.name for entry in tmp_path.iterdir()] == ["file.txt"]


def test_atomic_write_failure_keeps_old_content(tmp_path, monkeypatch):
    target = tmp_path / "file.txt"
    target.write_bytes(b"old")

    def fail(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr("bewerbung.util.os.fsync", fail)
    with pytest.raises(OSError):
        atomic_write_bytes(target, b"new")
    assert target.read_bytes() == b"old"
    assert not [entry for entry in tmp_path.iterdir() if entry.name.startswith(".")]


def test_normalize_collapses_and_unifies():
    assert normalize("  Muster\u00a0 Firma \u2013  GmbH ") == "Muster Firma - GmbH"
    assert normalize("Straße") == "Straße"


def test_sha256_helpers(tmp_path):
    assert sha256_bytes(b"abc") == sha256_bytes(b"abc")
    assert sha256_bytes(b"abc") != sha256_bytes(b"abd")
    path = tmp_path / "f"
    path.write_bytes(b"abc")
    assert sha256_file(path) == sha256_bytes(b"abc")


def test_german_long_date():
    assert german_long_date(date(2026, 12, 13)) == "13. Dezember 2026"
    assert german_long_date(date(2026, 3, 1)) == "1. März 2026"


def test_parse_iso_date():
    assert parse_iso_date("2026-12-13") == date(2026, 12, 13)
    with pytest.raises(ContentError, match="YYYY-MM-DD"):
        parse_iso_date("13.12.2026")


def test_application_slug_removes_salutation_and_unsafe_chars():
    assert application_slug("SAP SE", "Entwickler (m/w/d)") == "SAP SE - Entwickler"
    assert application_slug('Firma: "Test"', "Titel/Teil") == "Firma Test - Titel-Teil"
    assert application_slug("A", "B", max_length=3) == "A"


def test_application_slug_strips_path_separators():
    slug = application_slug("A/B\\C", "D:E")
    assert "/" not in slug
    assert "\\" not in slug
    assert ":" not in slug


def test_folder_name_is_zero_padded():
    name = folder_name(7, "Firma", "Titel", date(2026, 1, 2))
    assert name == "007 - Firma - Titel - 2026-01-02"


def test_folder_name_requires_usable_slug():
    with pytest.raises(ContentError):
        folder_name(1, ".", "-", date(2026, 1, 1))
