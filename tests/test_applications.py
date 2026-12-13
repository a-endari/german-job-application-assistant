"""applications.py: numbering, creation, lookup, status and follow-ups."""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from bewerbung.applications import (
    FOLLOWUP_DAYS,
    Application,
    create_application,
    find_application,
    initial_slot_values,
    iter_applications,
    next_number,
    update_status,
)
from bewerbung.errors import (
    AmbiguousApplication,
    ApplicationError,
    ApplicationNotFound,
)
from bewerbung.util import read_json, write_json
from conftest import DAY, FIRMA, TITEL, make_bare_application

# --------------------------------------------------------------------------
# next_number / create_application
# --------------------------------------------------------------------------


def test_next_number_empty_dir(tmp_path):
    assert next_number(tmp_path / "2026") == 1


def test_next_number_ignores_unrelated_entries(tmp_path):
    (tmp_path / "001 - A").mkdir()
    (tmp_path / "007 - B").mkdir()
    (tmp_path / "Anschreiben.docx").write_text("x")
    (tmp_path / "notiz.md").write_text("x")
    assert next_number(tmp_path) == 8


def test_create_application_full_structure(paths, profile):
    folder = create_application(
        paths,
        profile,
        firma=FIRMA,
        titel=TITEL,
        kennziffer="12345",
        quelle="StepStone",
        url="https://example.com/job",
        day=DAY,
    )

    assert folder.parent == paths.home / "2026"
    assert (
        folder.name
        == "001 - Beispiel Medizintechnik GmbH - Servicetechniker Medizintechnik - 2026-12-13"
    )
    assert (folder / "meta.json").exists()
    assert (folder / "content.json").exists()
    assert (folder / "layout.json").exists()
    assert (folder / "job.md").exists()
    assert (folder / "Anschreiben.docx").exists()
    assert (folder / "Lebenslauf.docx").exists()
    # No placeholder email: it is only written once there is something to send.
    assert not (folder / "email.md").exists()

    meta = read_json(folder / "meta.json")
    assert meta["nummer"] == 1
    assert meta["firma"] == FIRMA
    assert meta["kennziffer"] == "12345"
    assert meta["quelle"] == "StepStone"

    content = read_json(folder / "content.json")
    assert content["anschreiben"]["ort_datum_lang"] == "Musterstadt, den 13. Dezember 2026"
    assert content["lebenslauf"]["ort_datum"] == "Musterstadt 13.12.2026"
    assert content["email"] == {"betreff": "", "text": ""}
    assert content["gehalt"]["von"] is None

    job = (folder / "job.md").read_text(encoding="utf-8")
    assert f"# {FIRMA} — {TITEL}" in job
    assert "## Inserat" in job


def test_create_application_increments_number(paths, profile):
    first = create_application(paths, profile, firma="A", titel="B", day=DAY)
    second = create_application(paths, profile, firma="C", titel="D", day=DAY)
    assert first.name.startswith("001 ")
    assert second.name.startswith("002 ")


def test_create_application_separate_years(paths, profile):
    create_application(paths, profile, firma="A", titel="B", day=date(2025, 5, 1))
    second = create_application(paths, profile, firma="A", titel="B", day=date(2026, 5, 1))
    assert second.name.startswith("001 ")
    assert second.parent.name == "2026"


def test_create_application_rejects_empty_input(paths, profile):
    with pytest.raises(ApplicationError, match="dürfen nicht leer"):
        create_application(paths, profile, firma="  ", titel="Titel", day=DAY)
    with pytest.raises(ApplicationError, match="dürfen nicht leer"):
        create_application(paths, profile, firma="Firma", titel="", day=DAY)


def test_create_application_does_not_modify_templates(paths, profile):
    templates = sorted(paths.base.glob("*.docx"))
    before = {path.name: path.read_bytes() for path in templates}

    folder = create_application(paths, profile, firma="A", titel="B", day=DAY)

    assert {path.name: path.read_bytes() for path in templates} == before
    assert (folder / "Anschreiben.docx").read_bytes() == before["Anschreiben_Muster.docx"]


# --------------------------------------------------------------------------
# find_application
# --------------------------------------------------------------------------


def test_find_application_by_number(paths, profile):
    folder = create_application(paths, profile, firma="A", titel="B", day=DAY)
    assert find_application(paths, "001") == folder
    assert find_application(paths, "1") == folder


def test_find_application_by_exact_name(paths, profile):
    folder = create_application(paths, profile, firma="A", titel="B", day=DAY)
    assert find_application(paths, folder.name) == folder


def test_find_application_by_fragment(paths, profile):
    folder = create_application(paths, profile, firma="Musterfirma", titel="Entwickler", day=DAY)
    assert find_application(paths, "musterfirma") == folder
    assert find_application(paths, "entwickler") == folder


def test_find_application_by_path(paths, profile):
    folder = create_application(paths, profile, firma="A", titel="B", day=DAY)
    assert find_application(paths, str(folder)) == folder


def test_find_application_path_must_be_folder(paths, profile):
    folder = create_application(paths, profile, firma="A", titel="B", day=DAY)
    content = folder / "content.json"
    with pytest.raises(ApplicationNotFound, match="kein Ordner"):
        find_application(paths, str(content))


def test_find_application_path_must_look_like_application(paths, tmp_path):
    folder = tmp_path / "irgendwas"
    folder.mkdir()
    with pytest.raises(ApplicationNotFound, match="kein Bewerbungsordner"):
        find_application(paths, str(folder))


def test_find_application_no_applications(paths):
    with pytest.raises(ApplicationNotFound, match="Keine Bewerbungen"):
        find_application(paths, "001")


def test_find_application_not_found(paths, profile):
    create_application(paths, profile, firma="A", titel="B", day=DAY)
    with pytest.raises(ApplicationNotFound, match="Keine Bewerbung gefunden"):
        find_application(paths, "999")


def test_find_application_refuses_ambiguity(paths):
    make_bare_application(paths.home, 2025, "001 - Firma - Titel - 2025-01-01")
    make_bare_application(paths.home, 2026, "001 - Firma - Titel - 2026-01-01")

    with pytest.raises(AmbiguousApplication) as excinfo:
        find_application(paths, "001")

    message = str(excinfo.value)
    assert "2025" in message
    assert "2026" in message
    assert "vollständigen Ordnernamen" in message


def test_find_application_exact_name_wins_over_number(paths):
    make_bare_application(paths.home, 2025, "001 - Firma - Titel - 2025-01-01")
    exact = make_bare_application(paths.home, 2026, "001 - Andere - Sache - 2026-01-01")
    # Both carry number 1, but the full name matches exactly one folder.
    assert find_application(paths, exact.name) == exact


def test_iter_applications_skips_hidden_and_base(paths, profile):
    create_application(paths, profile, firma="A", titel="B", day=DAY)
    hidden = paths.home / "2026" / ".cache"
    hidden.mkdir()
    write_json(hidden / "meta.json", {"nummer": 99, "firma": "X", "titel": "Y"})
    write_json(paths.base / "meta.json", {"nummer": 0, "firma": "X", "titel": "Y"})

    applications = iter_applications(paths)
    assert [app.firma for app in applications] == ["A"]


# --------------------------------------------------------------------------
# Status / follow-up
# --------------------------------------------------------------------------


def test_update_status_and_followup_dates(paths, profile):
    folder = create_application(paths, profile, firma="A", titel="B", day=DAY)
    sent = date(2026, 12, 1)

    status = update_status(folder, gesendet="email", today=sent)
    assert status == {"gesendet_am": "2026-12-01", "kanal": "email"}

    app = iter_applications(paths)[0]
    assert app.sent_on == sent
    assert app.followup_date == sent + timedelta(days=FOLLOWUP_DAYS)
    assert app.followup_due(sent) is False
    assert app.followup_due(sent + timedelta(days=FOLLOWUP_DAYS)) is True

    update_status(folder, followup_done=True, today=sent + timedelta(days=12))
    app = iter_applications(paths)[0]
    assert app.followup_done_on == sent + timedelta(days=12)
    assert app.followup_due(sent + timedelta(days=30)) is False

    # Sending again starts a new follow-up cycle.
    update_status(folder, gesendet="portal", today=sent + timedelta(days=20))
    app = iter_applications(paths)[0]
    assert app.followup_done_on is None
    assert app.status["kanal"] == "portal"


def test_update_status_appends_notes(paths, profile):
    folder = create_application(paths, profile, firma="A", titel="B", day=DAY)
    update_status(folder, notiz="Erste Notiz", today=DAY)
    status = update_status(folder, notiz="Zweite Notiz", today=DAY)
    assert [note["text"] for note in status["notizen"]] == ["Erste Notiz", "Zweite Notiz"]


def test_application_properties_tolerate_bad_dates():
    app = Application(
        folder=None,
        meta={"nummer": "3", "firma": "F", "titel": "T"},
        status={"gesendet_am": "kaputt", "followup_erledigt": "01.01.2026"},
    )
    assert app.number == 0
    assert app.sent_on is None
    assert app.followup_done_on is None
    assert app.followup_date is None
    assert app.followup_due(date(2026, 1, 1)) is False


def test_initial_slot_values_updates_only_dates(profile):
    from bewerbung.layout import LINE, PARAGRAPH, Slot

    slots = [
        Slot(key="absatz_1", loc="body:7", mode=PARAGRAPH, line=None, expect="Text"),
        Slot(
            key="ort_datum_lang",
            loc="body:2",
            mode=LINE,
            line=0,
            expect="Musterstadt, den 1. Januar 2026",
        ),
        Slot(
            key="ort_datum",
            loc="tbl:1:r19:c3:p2",
            mode=PARAGRAPH,
            line=None,
            expect="Musterstadt 01.01.2026",
        ),
    ]

    values = initial_slot_values(profile, slots, DAY)
    assert values["absatz_1"] == "Text"
    assert values["ort_datum_lang"] == "Musterstadt, den 13. Dezember 2026"
    assert values["ort_datum"] == "Musterstadt 13.12.2026"


def test_initial_slot_values_without_city_keeps_text(profile):
    from bewerbung.layout import LINE, Slot

    profile.data["stadt"] = ""
    slot = Slot(
        key="ort_datum_lang", loc="body:2", mode=LINE, line=0, expect="Berlin, den 1. Januar 2026"
    )
    assert initial_slot_values(profile, [slot], DAY)["ort_datum_lang"] == (
        "Berlin, den 13. Dezember 2026"
    )


def test_read_json_meta_failure_does_not_break_listing(paths):
    make_bare_application(paths.home, 2026, "001 - Firma - Titel - 2026-01-01")
    broken = paths.home / "2026" / "002 - Kaputt - Titel - 2026-01-01"
    broken.mkdir()
    (broken / "meta.json").write_text("{kaputt", encoding="utf-8")
    assert len(iter_applications(paths)) == 1


def test_content_json_is_valid_json(paths, profile):
    folder = create_application(paths, profile, firma="A", titel="B", day=DAY)
    assert isinstance(json.loads((folder / "content.json").read_text(encoding="utf-8")), dict)
