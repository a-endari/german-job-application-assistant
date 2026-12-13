"""layout.py: slot map, baselining, drift checks."""

from __future__ import annotations

import json
import re

import pytest

from bewerbung.errors import ContentError, TemplateStructureError
from bewerbung.layout import (
    DEFAULT_SLOTS,
    DOCUMENT_KEYS,
    LINE,
    LOCKED_SLOTS,
    PARAGRAPH,
    Slot,
    baseline_layout,
    check_slot,
    current_value,
    load_layout,
    load_slot_definitions,
    locate_span,
    save_layout,
    slots_for,
)
from conftest import TEMPLATES, make_document


def test_default_map_covers_both_documents():
    assert DOCUMENT_KEYS == ("anschreiben", "lebenslauf")
    assert {slot["key"] for slot in DEFAULT_SLOTS["anschreiben"]} >= {
        "empfaenger_firma",
        "ort_datum_lang",
        "betreff",
        "anrede",
        "absatz_1",
        "absatz_6",
        "gruss",
        "signatur",
    }
    assert DEFAULT_SLOTS["lebenslauf"][0]["loc"] == "tbl:1:r19:c3:p2"
    assert frozenset({"signatur"}) == LOCKED_SLOTS


def test_baseline_layout_matches_example_templates():
    layout = baseline_layout(
        {
            "anschreiben": TEMPLATES / "Anschreiben_Muster.docx",
            "lebenslauf": TEMPLATES / "Lebenslauf_Basis.docx",
        }
    )

    assert layout["version"] == 1
    write_slots = {slot["key"]: slot for slot in layout["slots"]["anschreiben"]}
    assert write_slots["empfaenger_firma"]["expect"] == "Musterfirma Medizintechnik GmbH"
    assert write_slots["empfaenger_strasse"]["expect"] == "Musterstraße 1"
    assert write_slots["empfaenger_ort"]["expect"] == "12345 Musterstadt"
    assert write_slots["ort_datum_lang"]["expect"] == "Musterstadt, den 1. Januar 2026"
    assert write_slots["anrede"]["expect"] == "Sehr geehrte Damen und Herren,"
    assert write_slots["absatz_1"]["mode"] == PARAGRAPH
    assert write_slots["empfaenger_firma"]["mode"] == LINE

    cv = layout["slots"]["lebenslauf"][0]
    assert cv["expect"] == " Musterstadt 01.01.2026"


def test_baseline_layout_rejects_bad_locator():
    with pytest.raises(TemplateStructureError, match="Vorlage"):
        baseline_layout(
            {
                "anschreiben": TEMPLATES / "Anschreiben_Muster.docx",
                "lebenslauf": TEMPLATES / "Lebenslauf_Basis.docx",
            },
            definitions={
                "anschreiben": [{"key": "x", "loc": "body:999", "mode": PARAGRAPH, "line": None}],
                "lebenslauf": DEFAULT_SLOTS["lebenslauf"],
            },
        )


def test_baseline_layout_rejects_missing_line():
    with pytest.raises(TemplateStructureError, match="verlangt Zeile"):
        baseline_layout(
            {
                "anschreiben": TEMPLATES / "Anschreiben_Muster.docx",
                "lebenslauf": TEMPLATES / "Lebenslauf_Basis.docx",
            },
            definitions={
                "anschreiben": [{"key": "x", "loc": "body:2", "mode": LINE, "line": 9}],
                "lebenslauf": DEFAULT_SLOTS["lebenslauf"],
            },
        )


def test_custom_slots_are_loaded_from_00_base(tmp_path):
    custom = {
        "anschreiben": [{"key": "betreff", "loc": "body:4", "mode": PARAGRAPH}],
        "lebenslauf": [{"key": "ort_datum", "loc": "tbl:1:r19:c3:p2", "mode": PARAGRAPH}],
    }
    (tmp_path / "slots.json").write_text(json.dumps(custom), encoding="utf-8")

    definitions = load_slot_definitions(tmp_path)

    assert definitions["anschreiben"] == [
        {"key": "betreff", "loc": "body:4", "mode": PARAGRAPH, "line": None}
    ]


@pytest.mark.parametrize(
    "payload, message",
    [
        ([], "JSON-Objekt"),
        ({"anschreiben": []}, "fehlt oder ist leer"),
        (
            {"anschreiben": [{"loc": "body:4"}], "lebenslauf": DEFAULT_SLOTS["lebenslauf"]},
            "Feld 'key' fehlt",
        ),
        (
            {
                "anschreiben": [{"key": "a", "loc": "body:4", "mode": "zebra"}],
                "lebenslauf": DEFAULT_SLOTS["lebenslauf"],
            },
            "unbekannter Modus",
        ),
        (
            {
                "anschreiben": [{"key": "a", "loc": "body:1", "mode": LINE}],
                "lebenslauf": DEFAULT_SLOTS["lebenslauf"],
            },
            "ganzzahlige 'line'",
        ),
        (
            {"anschreiben": ["quatsch"], "lebenslauf": DEFAULT_SLOTS["lebenslauf"]},
            "ungültiger Slot",
        ),
    ],
)
def test_custom_slots_validation(tmp_path, payload, message):
    (tmp_path / "slots.json").write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ContentError, match=message):
        load_slot_definitions(tmp_path)


def test_load_and_save_layout_roundtrip(tmp_path):
    layout = {"version": 1, "slots": {"anschreiben": [], "lebenslauf": []}}
    save_layout(tmp_path, layout)
    assert load_layout(tmp_path) == layout
    assert (tmp_path / "layout.json").exists()


def test_load_layout_missing_returns_none(tmp_path):
    assert load_layout(tmp_path) is None


def test_load_layout_invalid(tmp_path):
    (tmp_path / "layout.json").write_text('{"version": 1}', encoding="utf-8")
    with pytest.raises(ContentError, match="keine gültige Layout-Datei"):
        load_layout(tmp_path)


def test_slots_for_validates_structure():
    layout = {
        "slots": {
            "anschreiben": [
                {"key": "a", "loc": "body:1", "mode": PARAGRAPH, "line": None, "expect": "x"}
            ]
        }
    }
    slots = slots_for(layout, "anschreiben")
    assert slots == [Slot(key="a", loc="body:1", mode=PARAGRAPH, line=None, expect="x")]

    with pytest.raises(ContentError, match="keine Slots"):
        slots_for(layout, "lebenslauf")

    with pytest.raises(ContentError, match="unbekannter Modus"):
        slots_for(
            {"slots": {"anschreiben": [{"key": "a", "loc": "b", "mode": "x", "expect": "y"}]}},
            "anschreiben",
        )

    with pytest.raises(ContentError, match="doppelte"):
        slots_for(
            {
                "slots": {
                    "anschreiben": [
                        {"key": "a", "loc": "b", "mode": PARAGRAPH, "line": None, "expect": "y"},
                        {"key": "a", "loc": "b", "mode": PARAGRAPH, "line": None, "expect": "y"},
                    ]
                }
            },
            "anschreiben",
        )

    with pytest.raises(ContentError, match="unvollständiger"):
        slots_for({"slots": {"anschreiben": [{"key": "a"}]}}, "anschreiben")


def test_check_slot_detects_drift():
    paragraph = make_document("Musterstadt, den 1. Januar 2026").paragraphs[0]
    slot = Slot(
        key="ort_datum_lang",
        loc="body:2",
        mode=LINE,
        line=0,
        expect="Musterstadt, den 1. Januar 2026",
    )
    assert check_slot(slot, paragraph) is None

    drifted = make_document("Musterstadt, den 2. Januar 2026").paragraphs[0]
    problem = check_slot(slot, drifted)
    assert problem is not None
    assert "Vorlage weicht" in problem
    assert "2. Januar" in problem


def test_check_slot_missing_line():
    paragraph = make_document("nur eine Zeile").paragraphs[0]
    slot = Slot(key="x", loc="body:0", mode=LINE, line=3, expect="egal")
    problem = check_slot(slot, paragraph)
    assert problem is not None
    assert "Zeile 3 existiert nicht" in problem


def test_locate_span_and_current_value():
    paragraph = make_document("\nMusterfirma\nStraße 1").paragraphs[0]
    line_slot = Slot(key="firma", loc="body:0", mode=LINE, line=0, expect="Musterfirma")
    assert locate_span(paragraph, line_slot) == (1, 12)
    assert current_value(paragraph, line_slot) == "Musterfirma"

    paragraph_slot = Slot(key="all", loc="body:0", mode=PARAGRAPH, line=None, expect="x")
    assert current_value(paragraph, paragraph_slot) == "\nMusterfirma\nStraße 1"

    out_of_range = Slot(key="x", loc="body:0", mode=LINE, line=5, expect="x")
    assert locate_span(paragraph, out_of_range) is None
    assert current_value(paragraph, out_of_range) is None


def test_default_layout_contains_positions_only():
    """The committed default map names positions, never text or people."""
    for entries in DEFAULT_SLOTS.values():
        for slot in entries:
            assert set(slot) == {"key", "loc", "mode", "line"}
            assert re.match(r"^(body:\d+|tbl:\d+:r\d+:c\d+:p\d+)$", slot["loc"])
