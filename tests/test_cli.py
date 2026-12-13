"""cli.py: exit codes, German messages, command wiring."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from bewerbung import pdf
from bewerbung.applications import iter_applications, update_status
from bewerbung.cli import main
from bewerbung.errors import PdfError
from bewerbung.pdf import MIN_PDF_BYTES
from conftest import FIRMA, TITEL, make_application


class CliConverter:
    name = "cli-fake"

    def __init__(self, *, fail: bool = False):
        self.fail = fail
        self.calls = 0

    def available(self) -> bool:
        return True

    def convert(self, source: Path, target: Path) -> None:
        self.calls += 1
        if self.fail:
            raise PdfError("Testkonverter kaputt")
        body = b"%PDF-1.4\n<< /Type /Page >>\n"
        target.write_bytes(body + b"0" * (MIN_PDF_BYTES - len(body)))


def run(capsys, *argv):
    code = main([str(item) for item in argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_new_creates_application(home, paths, capsys):
    code, out, err = run(
        capsys,
        "--home",
        home,
        "new",
        "--firma",
        FIRMA,
        "--titel",
        TITEL,
        "--datum",
        "2026-12-13",
        "--quelle",
        "StepStone",
    )

    assert code == 0
    assert err == ""
    assert "Angelegt" in out
    applications = iter_applications(paths)
    assert len(applications) == 1
    assert str(applications[0].folder) in out
    assert (applications[0].folder / "job.md").exists()


def test_new_reports_invalid_date(home, capsys):
    code, out, err = run(
        capsys, "--home", home, "new", "--firma", FIRMA, "--titel", TITEL, "--datum", "13.12.2026"
    )
    assert code == 1
    assert out == ""
    assert "Ungültiges Datum" in err


def test_new_without_profile(home, capsys):
    (home / "00_Base" / "profile.json").unlink()
    code, out, err = run(capsys, "--home", home, "new", "--firma", FIRMA, "--titel", TITEL)
    assert code == 1
    assert "profile.json fehlt" in err


def test_fill_success_and_check(home, paths, profile, content_example, capsys):
    folder = make_application(paths, profile, content_example)

    code, out, err = run(capsys, "--home", home, "fill", "001")
    assert code == 0
    assert err == ""
    assert "Anschreiben.docx" in out
    assert "email.md" in out
    assert "Gehalt (Schätzung)" in out

    code, out, err = run(capsys, "--home", home, "fill", "001", "--check")
    assert code == 0
    assert "OK — alle Felder passen zur Vorlage" in out
    assert folder.name in out


def test_fill_unknown_application(home, capsys):
    code, _, err = run(capsys, "--home", home, "fill", "999")
    assert code == 1
    assert "Keine Bewerbungen" in err


def test_fill_manual_edit_needs_force(home, paths, profile, content_example, capsys):
    folder = make_application(paths, profile, content_example)
    run(capsys, "--home", home, "fill", "001")

    from docx import Document

    document = Document(folder / "Anschreiben.docx")
    document.add_paragraph("Hand")
    document.save(folder / "Anschreiben.docx")

    code, _, err = run(capsys, "--home", home, "fill", "001")
    assert code == 1
    assert "--force" in err

    code, out, _ = run(capsys, "--home", home, "fill", "001", "--force")
    assert code == 0
    assert "geschrieben" in out


def test_pdf_success(home, paths, profile, content_example, capsys, monkeypatch):
    make_application(paths, profile, content_example)
    run(capsys, "--home", home, "fill", "001")
    converter = CliConverter()
    monkeypatch.setattr(pdf, "available_converters", lambda: [converter])

    code, out, err = run(capsys, "--home", home, "pdf", "001")

    assert code == 0, err
    assert "Anschreiben.pdf" in out
    assert "Lebenslauf.pdf" in out
    assert "cli-fake" in out
    assert converter.calls == 2


def test_pdf_failure_is_reported(home, paths, profile, content_example, capsys, monkeypatch):
    make_application(paths, profile, content_example)
    run(capsys, "--home", home, "fill", "001")
    monkeypatch.setattr(pdf, "available_converters", lambda: [CliConverter(fail=True)])

    code, out, err = run(capsys, "--home", home, "pdf", "001")

    assert code == 1
    assert "PDF-Konvertierung fehlgeschlagen" in err
    assert "Testkonverter kaputt" in err


def test_pdf_without_documents(home, paths, capsys):
    from conftest import make_bare_application

    make_bare_application(paths.home, 2026, "001 - Firma - Titel - 2026-01-01")
    code, _, err = run(capsys, "--home", home, "pdf", "001")
    assert code == 1
    assert "Keine .docx" in err


def test_status_requires_a_change(home, paths, profile, content_example, capsys):
    make_application(paths, profile, content_example)
    code, _, err = run(capsys, "--home", home, "status", "001")
    assert code == 1
    assert "Nichts zu ändern" in err


def test_status_updates_and_lists_followup(home, paths, profile, content_example, capsys):
    folder = make_application(paths, profile, content_example)
    make_application(paths, profile, content_example, firma="Zweite Firma", titel="Anderer Job")
    update_status(folder, gesendet="email", today=date.today() - timedelta(days=20))

    code, out, _ = run(capsys, "--home", home, "list")
    assert code == 0
    assert "FOLLOW-UP FÄLLIG" in out

    code, out, _ = run(capsys, "--home", home, "list", "--json")
    payload = json.loads(out)
    assert len(payload) == 2
    assert any(entry["followup_faellig"] for entry in payload)
    assert all(entry["followup_erledigt"] is None for entry in payload)

    code, out, _ = run(capsys, "--home", home, "status", "001", "--followup-erledigt")
    assert code == 0
    status = json.loads(out)
    assert status["followup_erledigt"] == date.today().isoformat()

    code, out, _ = run(capsys, "--home", home, "list")
    assert code == 0
    assert "FOLLOW-UP FÄLLIG" not in out
    assert "Follow-up erledigt" in out


def test_status_records_note(home, paths, profile, content_example, capsys):
    make_application(paths, profile, content_example)
    code, out, _ = run(capsys, "--home", home, "status", "001", "--notiz", "Telefonat")
    assert code == 0
    assert json.loads(out)["notizen"][0]["text"] == "Telefonat"


def test_list_empty(home, capsys):
    code, out, _ = run(capsys, "--home", home, "list")
    assert code == 0
    assert "Noch keine Bewerbungen" in out


def test_inspect_shows_body_and_table(home, capsys):
    template = home / "00_Base" / "Anschreiben_Muster.docx"
    code, out, err = run(capsys, "inspect", template)
    assert code == 0, err
    assert "body:0:" in out
    assert "Musterstadt, den 1. Januar 2026" in out

    code, out, _ = run(capsys, "inspect", template, "--runs")
    assert "run0" in out
    assert "bold" in out


def test_inspect_missing_file(capsys):
    code, _, err = run(capsys, "inspect", "/gibt/es/nicht.docx")
    assert code == 1
    assert "Datei nicht gefunden" in err


def test_layout_command(home, paths, profile, content_example, capsys):
    make_application(paths, profile, content_example)
    code, out, err = run(capsys, "--home", home, "layout", "001")
    assert code == 0, err
    assert "[anschreiben]" in out
    assert "[lebenslauf]" in out
    assert "OK" in out
    assert "ABWEICHUNG" not in out


def test_layout_without_layout_json(home, paths, profile, content_example, capsys):
    folder = make_application(paths, profile, content_example)
    (folder / "layout.json").unlink()
    code, _, err = run(capsys, "--home", home, "layout", "001")
    assert code == 1
    assert "Kein layout.json" in err


def test_text_command_prints_template(home, capsys):
    code, out, err = run(capsys, "--home", home, "text", "anschreiben")
    assert code == 0, err
    assert "Max Mustermann" in out
    assert "Sehr geehrte Damen und Herren," in out


def test_profile_command_reports_loaded_files(home, capsys):
    profile_path = home / "00_Base" / "profile.json"
    data = json.loads(profile_path.read_text(encoding="utf-8"))
    data["linkedin"] = "linkedin.com/in/example"
    profile_path.write_text(json.dumps(data), encoding="utf-8")
    (home / "00_Base" / "profile.md").write_text(
        "---\ntype: candidate-profile\nname: Max Mustermann\n---\n\n# Profil\n",
        encoding="utf-8",
    )

    code, out, err = run(capsys, "--home", home, "profile")

    assert code == 0, err
    assert f"Datenverzeichnis: {home.resolve()}" in out
    assert "profile.json:     OK" in out
    assert "Zusatzfelder: linkedin" in out
    assert "profile.md:       OK" in out
    assert "Front-Matter: type, name" in out
    assert str(home / "00_Base" / "Anschreiben_Muster.docx") in out
    assert str(home / "00_Base" / "Lebenslauf_Basis.docx") in out
    assert out.count(" OK  ") >= 4


def test_profile_command_without_markdown(home, capsys):
    code, out, err = run(capsys, "--home", home, "profile")
    assert code == 0, err
    assert "profile.md:       fehlt (optional)" in out


def test_profile_command_json(home, capsys):
    markdown = "---\ntype: candidate-profile\n---\n"
    (home / "00_Base" / "profile.md").write_text(markdown, encoding="utf-8")

    code, out, err = run(capsys, "--home", home, "profile", "--json")

    assert code == 0, err
    payload = json.loads(out)
    assert payload["home"] == str(home.resolve())
    assert payload["profile_json"]["required_present"] is True
    assert payload["profile_markdown"]["loaded"] is True
    assert payload["profile_markdown"]["bytes"] == len(markdown.encode("utf-8"))
    assert payload["profile_markdown"]["front_matter_keys"] == ["type"]
    assert set(payload["templates"]) == {"anschreiben", "lebenslauf"}
    assert payload["templates"]["anschreiben"]["bytes"] > 0


def test_profile_command_missing_profile(home, capsys):
    (home / "00_Base" / "profile.json").unlink()
    code, _, err = run(capsys, "--home", home, "profile")
    assert code == 1
    assert "profile.json fehlt" in err


def test_version(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "bewerbung 0.2.0" in out


def test_missing_command_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main([])
    assert excinfo.value.code == 2
