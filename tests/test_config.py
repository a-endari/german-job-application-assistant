"""config.py: data paths, profile validation, template resolution."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bewerbung.config import (
    DEFAULT_HOME,
    Paths,
    load_profile,
    resolve_home,
    template_path,
)
from bewerbung.errors import ConfigError
from conftest import EXAMPLES


def test_resolve_home_argument_wins(tmp_path, monkeypatch):
    monkeypatch.setenv("BEWERBUNG_HOME", str(tmp_path / "env"))
    paths = resolve_home(tmp_path / "argument")
    assert paths.home == (tmp_path / "argument").resolve()
    assert isinstance(paths, Paths)


def test_resolve_home_env(monkeypatch, tmp_path):
    monkeypatch.setenv("BEWERBUNG_HOME", str(tmp_path))
    assert resolve_home().home == tmp_path.resolve()


def test_resolve_home_default(monkeypatch):
    monkeypatch.delenv("BEWERBUNG_HOME", raising=False)
    assert resolve_home().home == Paths(Path(DEFAULT_HOME).expanduser().resolve()).home


def test_paths_base_and_years(home):
    paths = resolve_home(home)
    assert paths.base == home / "00_Base"
    assert paths.profile_path == home / "00_Base" / "profile.json"
    (home / "2025").mkdir()
    (home / "not-a-year").mkdir()
    assert [path.name for path in paths.years] == ["2025"]


def test_paths_years_missing_home(tmp_path):
    assert resolve_home(tmp_path / "nope").years == []


def test_load_profile(home):
    profile = load_profile(resolve_home(home))
    assert profile.name == "Max Mustermann"
    assert profile.stadt == "Musterstadt"
    assert profile.email == "max.mustermann@example.com"
    assert profile.anschreiben_datei == "Anschreiben_Muster.docx"
    assert profile.lebenslauf_datei == "Lebenslauf_Basis.docx"


def test_load_profile_missing(home):
    (home / "00_Base" / "profile.json").unlink()
    with pytest.raises(ConfigError, match="profile.json fehlt"):
        load_profile(resolve_home(home))


def test_load_profile_not_an_object(home):
    (home / "00_Base" / "profile.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ConfigError, match="JSON-Objekt"):
        load_profile(resolve_home(home))


@pytest.mark.parametrize("missing", ["anschreiben_datei", "lebenslauf_datei"])
def test_load_profile_requires_template_names(home, missing):
    path = home / "00_Base" / "profile.json"
    data = json.loads((EXAMPLES / "profile.example.json").read_text(encoding="utf-8"))
    data.pop(missing)
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match=missing):
        load_profile(resolve_home(home))


def test_load_profile_fills_optional_defaults(home):
    path = home / "00_Base" / "profile.json"
    path.write_text(
        json.dumps(
            {
                "anschreiben_datei": "Anschreiben_Muster.docx",
                "lebenslauf_datei": "Lebenslauf_Basis.docx",
            }
        ),
        encoding="utf-8",
    )
    profile = load_profile(resolve_home(home))
    assert profile.name == ""
    assert profile.stadt == ""
    assert profile.email == ""


def test_template_path_relative(home):
    paths = resolve_home(home)
    profile = load_profile(paths)
    path = template_path(paths, profile, "anschreiben")
    assert path == home / "00_Base" / "Anschreiben_Muster.docx"


def test_template_path_absolute(home, tmp_path):
    paths = resolve_home(home)
    profile = load_profile(paths)
    profile.data["anschreiben_datei"] = str(home / "00_Base" / "Anschreiben_Muster.docx")
    assert template_path(paths, profile, "anschreiben").is_absolute()


def test_template_path_missing(home):
    paths = resolve_home(home)
    profile = load_profile(paths)
    profile.data["anschreiben_datei"] = "Fehlt.docx"
    with pytest.raises(ConfigError, match="nicht gefunden"):
        template_path(paths, profile, "anschreiben")


def test_template_path_unknown_document(home):
    paths = resolve_home(home)
    profile = load_profile(paths)
    with pytest.raises(KeyError):
        template_path(paths, profile, "zeugs")
