"""documents.py: validation, rendering, overwrite protection, atomicity."""

from __future__ import annotations

import copy
import shutil

import pytest
from docx import Document

from bewerbung import documents
from bewerbung.documents import (
    TARGET_NAMES,
    ensure_layout,
    fill,
    load_content,
    load_state,
    maybe_write_email,
    overwrite_allowed,
    structure_signature,
    validate_content,
    verify_slots,
)
from bewerbung.docx_ops import ZERO_WIDTH
from bewerbung.errors import (
    ContentError,
    FillValidationError,
    ManualEditError,
)
from bewerbung.layout import Slot, baseline_layout, slots_for
from bewerbung.util import read_json, sha256_file, write_json
from conftest import TEMPLATES, make_application


def _templates(paths):
    return {
        "anschreiben": paths.base / "Anschreiben_Muster.docx",
        "lebenslauf": paths.base / "Lebenslauf_Basis.docx",
    }


# --------------------------------------------------------------------------
# validate_content
# --------------------------------------------------------------------------


def test_validate_content_reports_missing_and_wrong_types(paths, content_example):
    layout = baseline_layout(_templates(paths))
    slots = {key: slots_for(layout, key) for key in ("anschreiben", "lebenslauf")}
    content = read_json_like(content_example)

    content["anschreiben"].pop("betreff")
    content["anschreiben"]["anrede"] = 42
    content["anschreiben"]["tippfehler"] = "x"
    content["anschreiben"]["absatz_1"] = ""

    problems, warnings = validate_content(content, slots)

    fields = {(problem.document, problem.field) for problem in problems}
    assert ("anschreiben", "betreff") in fields
    assert ("anschreiben", "anrede") in fields
    assert any("muss ein String sein" in problem.message for problem in problems)
    assert any("unbekanntes Feld" in warning for warning in warnings)
    assert any("anschreiben.absatz_1: leer" in warning for warning in warnings)


def test_validate_content_missing_section():
    problems, _ = validate_content(
        {"lebenslauf": {}},
        {
            "anschreiben": [Slot("x", "body:0", "paragraph", None, "y")],
            "lebenslauf": [],
        },
    )
    assert problems[0].field == "-"


def test_validate_content_email_must_be_object():
    problems, _ = validate_content({"email": "nein"}, {"anschreiben": [], "lebenslauf": []})
    assert any(problem.document == "email" for problem in problems)


def read_json_like(content: dict) -> dict:
    return copy.deepcopy(content)


# --------------------------------------------------------------------------
# fill: happy path and formatting
# --------------------------------------------------------------------------


def test_fill_writes_both_documents_and_preserves_formatting(paths, profile, content_example):
    folder = make_application(paths, profile, content_example)

    report = fill(folder, paths, profile)

    assert report.written == [folder / "Anschreiben.docx", folder / "Lebenslauf.docx"]
    assert report.email_path == folder / "email.md"
    assert report.email_written is True
    assert not report.warnings

    anschreiben = Document(folder / "Anschreiben.docx")
    recipient = anschreiben.paragraphs[1]
    lines = recipient.text.split("\n")
    assert lines[1].lstrip(ZERO_WIDTH) == "Beispiel Medizintechnik GmbH"
    assert lines[2] == "Beispielweg 7"
    bold_company = next(run for run in recipient.runs if run.text == "Beispiel Medizintechnik GmbH")
    assert bold_company.bold is True
    assert anschreiben.paragraphs[2].text.startswith(" Musterstadt, den 13. Dezember 2026")
    assert anschreiben.paragraphs[4].runs[0].bold is True
    assert anschreiben.paragraphs[5].runs[0].text == "\n"
    assert "Sehr geehrte Frau Beispiel," in anschreiben.paragraphs[5].text
    assert anschreiben.paragraphs[7].runs[0].font.size.pt == 10.5

    lebenslauf = Document(folder / "Lebenslauf.docx")
    date_paragraph = lebenslauf.tables[1].rows[19].cells[3].paragraphs[2]
    assert date_paragraph.text == " Musterstadt 13.12.2026"

    # The master templates are never touched.
    assert sha256_file(paths.base / "Anschreiben_Muster.docx") == sha256_file(
        TEMPLATES / "Anschreiben_Muster.docx"
    )
    assert sha256_file(paths.base / "Lebenslauf_Basis.docx") == sha256_file(
        TEMPLATES / "Lebenslauf_Basis.docx"
    )

    state = load_state(folder)
    for name in TARGET_NAMES.values():
        assert state["documents"][name]["sha256"] == sha256_file(folder / name)
    assert state["email"]["sha256"] == sha256_file(folder / "email.md")


def test_fill_is_idempotent_for_documents_and_email(paths, profile, content_example):
    folder = make_application(paths, profile, content_example)
    fill(folder, paths, profile)
    first = {
        name: [paragraph.text for paragraph in Document(folder / name).paragraphs]
        for name in TARGET_NAMES.values()
    }
    first_cv = [cell.text for cell in Document(folder / "Lebenslauf.docx").tables[1].rows[19].cells]

    report = fill(folder, paths, profile)

    assert {
        name: [paragraph.text for paragraph in Document(folder / name).paragraphs]
        for name in TARGET_NAMES.values()
    } == first
    assert [
        cell.text for cell in Document(folder / "Lebenslauf.docx").tables[1].rows[19].cells
    ] == first_cv
    assert report.email_written is False


def test_fill_check_only_writes_nothing(paths, profile, content_example):
    folder = make_application(paths, profile, content_example)
    before = {name: sha256_file(folder / name) for name in TARGET_NAMES.values()}

    report = fill(folder, paths, profile, check_only=True)

    assert report.written == []
    assert report.email_path is None
    assert {name: sha256_file(folder / name) for name in TARGET_NAMES.values()} == before
    assert not (folder / "email.md").exists()


def test_fill_refuses_and_writes_nothing_on_invalid_content(paths, profile, content_example):
    folder = make_application(paths, profile, content_example)
    before = {name: sha256_file(folder / name) for name in TARGET_NAMES.values()}

    content_example["anschreiben"]["betreff"] = 123
    folder.joinpath("content.json").write_text(
        __import__("json").dumps(content_example, ensure_ascii=False), encoding="utf-8"
    )

    with pytest.raises(FillValidationError) as excinfo:
        fill(folder, paths, profile)

    assert "betreff" in str(excinfo.value)
    assert {name: sha256_file(folder / name) for name in TARGET_NAMES.values()} == before
    assert not (folder / "email.md").exists()


def test_fill_detects_template_drift(paths, profile, content_example):
    folder = make_application(paths, profile, content_example)

    template = paths.base / "Anschreiben_Muster.docx"
    document = Document(template)
    document.paragraphs[7].runs[0].text += " Geändert."
    document.save(template)

    with pytest.raises(FillValidationError, match="Vorlage weicht"):
        fill(folder, paths, profile)

    assert not (folder / "email.md").exists()


def test_fill_detects_missing_slot_line(paths, profile, content_example):
    folder = make_application(paths, profile, content_example)
    layout_path = folder / "layout.json"
    layout = read_json(layout_path)
    for slot in layout["slots"]["anschreiben"]:
        if slot["key"] == "empfaenger_firma":
            slot["line"] = 5
    write_json(layout_path, layout)

    with pytest.raises(FillValidationError, match="Zeile 5 existiert nicht"):
        fill(folder, paths, profile)


def test_fill_accept_layout_rebaselines(paths, profile, content_example):
    folder = make_application(paths, profile, content_example)
    layout_path = folder / "layout.json"
    layout = read_json(layout_path)
    layout["slots"]["anschreiben"][0]["expect"] = "veraltet"
    write_json(layout_path, layout)

    with pytest.raises(FillValidationError):
        fill(folder, paths, profile)

    report = fill(folder, paths, profile, accept_layout=True)
    assert report.written

    accepted = read_json(layout_path)
    assert accepted["slots"]["anschreiben"][0]["expect"] == "Musterfirma Medizintechnik GmbH"


def test_fill_warns_about_short_paragraphs_and_bad_dates(paths, profile, content_example):
    content_example["anschreiben"]["absatz_1"] = "kurz"
    content_example["anschreiben"]["ort_datum_lang"] = "irgendwann"
    content_example["anschreiben"]["signatur"] = "Jemand anders"
    folder = make_application(paths, profile, content_example)

    report = fill(folder, paths, profile)

    joined = "\n".join(report.warnings)
    assert "Seitenumbruch" in joined
    assert "kein deutsches Langdatum" in joined
    assert "signatur: geändert" in joined


def test_fill_validates_cv_date_format(paths, profile, content_example):
    content_example["lebenslauf"]["ort_datum"] = "ohne Datum"
    folder = make_application(paths, profile, content_example)

    report = fill(folder, paths, profile)

    assert any("kein Datum im Format" in warning for warning in report.warnings)


# --------------------------------------------------------------------------
# Overwrite protection
# --------------------------------------------------------------------------


def test_fill_refuses_to_overwrite_manual_edits(paths, profile, content_example):
    folder = make_application(paths, profile, content_example)
    fill(folder, paths, profile)

    document = Document(folder / "Anschreiben.docx")
    document.add_paragraph("Von Hand ergänzt")
    document.save(folder / "Anschreiben.docx")

    with pytest.raises(ManualEditError, match="--force"):
        fill(folder, paths, profile)

    assert "Von Hand ergänzt" in Document(folder / "Anschreiben.docx").paragraphs[-1].text


def test_fill_force_rebuilds_from_template(paths, profile, content_example):
    folder = make_application(paths, profile, content_example)
    fill(folder, paths, profile)

    document = Document(folder / "Anschreiben.docx")
    document.add_paragraph("Von Hand ergänzt")
    document.save(folder / "Anschreiben.docx")

    fill(folder, paths, profile, force=True)

    texts = [paragraph.text for paragraph in Document(folder / "Anschreiben.docx").paragraphs]
    assert "Von Hand ergänzt" not in texts


def test_overwrite_allowed_rules(tmp_path, paths, content_example):
    template = paths.base / "Anschreiben_Muster.docx"
    target = tmp_path / "Anschreiben.docx"

    assert overwrite_allowed(target, template, {}) is True

    shutil.copy2(template, target)
    assert overwrite_allowed(target, template, {}) is True

    document = Document(target)
    document.add_paragraph("Hand")
    document.save(target)
    assert overwrite_allowed(target, template, {}) is False

    state = {"documents": {"Anschreiben.docx": {"sha256": sha256_file(target)}}}
    assert overwrite_allowed(target, template, state) is True


def test_fill_does_not_overwrite_edited_email(paths, profile, content_example):
    folder = make_application(paths, profile, content_example)
    fill(folder, paths, profile)

    email_path = folder / "email.md"
    email_path.write_text("Von Hand bearbeitet", encoding="utf-8")
    content_example["email"]["text"] += "\nNachtrag."
    write_json(folder / "content.json", content_example)

    report = fill(folder, paths, profile)

    assert report.email_written is False
    assert email_path.read_text(encoding="utf-8") == "Von Hand bearbeitet"


def test_fill_force_overwrites_edited_email(paths, profile, content_example):
    folder = make_application(paths, profile, content_example)
    fill(folder, paths, profile)

    email_path = folder / "email.md"
    email_path.write_text("Von Hand bearbeitet", encoding="utf-8")
    content_example["email"]["text"] += "\nNachtrag."
    write_json(folder / "content.json", content_example)

    report = fill(folder, paths, profile, force=True)

    assert report.email_written is True
    assert "Nachtrag." in email_path.read_text(encoding="utf-8")


def test_maybe_write_email_without_content(tmp_path):
    path, written = maybe_write_email(tmp_path, {"email": {}}, {}, force=False)
    assert path is None
    assert written is False


def test_maybe_write_email_records_hash(tmp_path):
    content = {"email": {"betreff": "Hi", "text": "Text"}}
    state: dict = {}
    path, written = maybe_write_email(tmp_path, content, state, force=False)
    assert path is not None and written is True
    assert state["email"]["sha256"] == sha256_file(path)

    unchanged, written_again = maybe_write_email(tmp_path, content, state, force=False)
    assert unchanged == path
    assert written_again is False


# --------------------------------------------------------------------------
# Atomicity
# --------------------------------------------------------------------------


def test_failed_verification_leaves_old_files_untouched(
    paths, profile, content_example, monkeypatch
):
    folder = make_application(paths, profile, content_example)
    before = {name: sha256_file(folder / name) for name in TARGET_NAMES.values()}

    monkeypatch.setattr(documents, "verify_slots", lambda document, prepared: ["kaputt"])

    with pytest.raises(FillValidationError, match="kaputt"):
        fill(folder, paths, profile)

    assert {name: sha256_file(folder / name) for name in TARGET_NAMES.values()} == before
    leftovers = [path.name for path in folder.iterdir() if path.name.endswith(".tmp")]
    assert leftovers == []


def test_structure_signature_is_stable_across_save(paths, profile):
    source = paths.base / "Anschreiben_Muster.docx"
    document = Document(source)
    signature = structure_signature(document)
    assert signature == structure_signature(Document(source))
    assert len(signature[1]) == len(document.tables)


def test_verify_slots_reports_missing_line():
    from bewerbung.documents import PreparedDocument
    from bewerbung.layout import LINE
    from conftest import make_document

    document = make_document("nur eine Zeile")
    prepared = PreparedDocument(
        doc_key="anschreiben",
        source=None,
        target=None,
        document=document,
        expected=[("body:0", LINE, 3, "x")],
    )
    failures = verify_slots(document, prepared)
    assert failures and "Zeile 3" in failures[0]


# --------------------------------------------------------------------------
# Layout bootstrap
# --------------------------------------------------------------------------


def test_ensure_layout_creates_then_reuses(paths, profile, content_example):
    folder = make_application(paths, profile, content_example)
    (folder / "layout.json").unlink()

    created = ensure_layout(folder, paths, profile)
    assert (folder / "layout.json").exists()

    again = ensure_layout(folder, paths, profile)
    assert again == created


def test_load_content_requires_object(tmp_path):
    (tmp_path / "content.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ContentError, match="JSON-Objekt"):
        load_content(tmp_path)
