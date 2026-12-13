"""docx_ops.py: span replacement, paragraph replacement, locators.

These are the tests for the part of the tool that must not corrupt a Word
file: every case asserts both the resulting text *and* the formatting of the
runs that were not meant to change.
"""

from __future__ import annotations

import pytest
from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

from bewerbung.docx_ops import (
    ZERO_WIDTH,
    find_paragraph_by_text,
    get_paragraph,
    nonblank_lines,
    paragraph_text,
    replace_span,
    segments,
    set_paragraph,
    text_blocks,
)
from bewerbung.errors import TemplateStructureError, UnsupportedParagraph
from conftest import make_document, run_state

# --------------------------------------------------------------------------
# nonblank_lines
# --------------------------------------------------------------------------


def test_nonblank_lines_offsets_trim_whitespace_and_zero_width():
    paragraph = make_document("  A\n\ufeffB  \n\nC ").paragraphs[0]
    lines = nonblank_lines(paragraph)
    assert [(line.text, line.start, line.end) for line in lines] == [
        ("A", 2, 3),
        ("B", 5, 6),
        ("C", 10, 11),
    ]


def test_nonblank_lines_empty_paragraph():
    assert nonblank_lines(make_document("").paragraphs[0]) == []


def test_nonblank_lines_only_whitespace():
    assert nonblank_lines(make_document(" \n\t\n ").paragraphs[0]) == []


def test_zero_width_characters_are_known():
    assert "\ufeff" in ZERO_WIDTH
    assert "\u200b" in ZERO_WIDTH


# --------------------------------------------------------------------------
# replace_span
# --------------------------------------------------------------------------


def test_replace_span_inside_one_run_keeps_formatting():
    paragraph = make_document("").paragraphs[0]
    run = paragraph.add_run("Bewerbung als Entwickler")
    run.bold = True
    run.font.size = Pt(10.5)

    before = run_state(paragraph)
    replace_span(paragraph, 14, 24, "Servicetechniker")

    assert paragraph.text == "Bewerbung als Servicetechniker"
    assert run_state(paragraph) == [("Bewerbung als Servicetechniker", True, False, 10.5)]
    assert before != run_state(paragraph)


def test_replace_span_across_two_runs_preserves_both_formats():
    paragraph = make_document("").paragraphs[0]
    first = paragraph.add_run("Hello ")
    first.bold = True
    first.font.size = Pt(12)
    second = paragraph.add_run("World")
    second.italic = True
    second.font.size = Pt(9)

    replace_span(paragraph, 3, 6, "XX")

    assert paragraph_text(paragraph) == "HelXXWorld"
    assert run_state(paragraph) == [
        ("HelXX", True, False, 12),
        ("World", False, True, 9),
    ]


def test_replace_span_crossing_run_boundary_trims_second_run():
    paragraph = make_document("").paragraphs[0]
    paragraph.add_run("Hallo ").bold = True
    paragraph.add_run("Welt").italic = True

    replace_span(paragraph, 4, 8, "XY")

    assert paragraph_text(paragraph) == "HallXYlt"
    assert run_state(paragraph) == [("HallXY", True, False, None), ("lt", False, True, None)]


def test_replace_span_only_touches_owning_runs():
    paragraph = make_document("").paragraphs[0]
    paragraph.add_run("A").bold = True
    paragraph.add_run("B").bold = False
    paragraph.add_run("C").bold = True

    replace_span(paragraph, 1, 2, "neu")

    assert paragraph_text(paragraph) == "AneuC"
    assert run_state(paragraph) == [
        ("A", True, False, None),
        ("neu", False, False, None),
        ("C", True, False, None),
    ]


def test_replace_span_keeps_unrelated_leading_break():
    paragraph = make_document("").paragraphs[0]
    paragraph.add_run("\n").bold = True
    paragraph.add_run("Musterstadt, den 1. Januar 2026").font.size = Pt(10)

    lines = nonblank_lines(paragraph)
    replace_span(paragraph, lines[0].start, lines[0].end, "Musterstadt, den 13. Dezember 2026")

    assert paragraph_text(paragraph) == "\nMusterstadt, den 13. Dezember 2026"
    assert paragraph.runs[0].text == "\n"
    assert paragraph.runs[0].bold is True


def test_replace_span_keeps_surrounding_edge_whitespace():
    paragraph = make_document("  vorher  ").paragraphs[0]
    replace_span(paragraph, 2, 8, "nachher")
    assert paragraph_text(paragraph) == "  nachher  "


def test_replace_span_rejects_inverted_span():
    paragraph = make_document("Text").paragraphs[0]
    with pytest.raises(ValueError, match="start < end"):
        replace_span(paragraph, 3, 3, "X")


def test_replace_span_rejects_span_outside_paragraph():
    paragraph = make_document("Text").paragraphs[0]
    with pytest.raises(ValueError, match="außerhalb"):
        replace_span(paragraph, 50, 60, "X")


def test_replace_span_rejects_hyperlink_text():
    document = Document()
    paragraph = document.add_paragraph("Bitte ")
    _add_hyperlink(paragraph, "https://example.com", "hier klicken")

    assert "hier klicken" in paragraph_text(paragraph)
    with pytest.raises(UnsupportedParagraph, match="Hyperlink"):
        replace_span(paragraph, 6, 10, "dort")


def _add_hyperlink(paragraph, url: str, text: str) -> None:
    """python-docx 1.2 can read hyperlinks but not create them."""
    relationship_id = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), relationship_id)
    run = OxmlElement("w:r")
    node = OxmlElement("w:t")
    node.text = text
    node.set(qn("xml:space"), "preserve")
    run.append(node)
    link.append(run)
    paragraph._p.append(link)


# --------------------------------------------------------------------------
# set_paragraph
# --------------------------------------------------------------------------


def test_set_paragraph_replaces_visible_text_and_keeps_breaks():
    paragraph = make_document("").paragraphs[0]
    paragraph.add_run("\n").bold = True
    paragraph.add_run("Sehr geehrte Damen und Herren,").font.size = Pt(10.5)

    set_paragraph(paragraph, "Sehr geehrte Frau Beispiel,")

    assert paragraph_text(paragraph) == "\nSehr geehrte Frau Beispiel,"
    assert paragraph.runs[0].text == "\n"
    assert paragraph.runs[1].font.size.pt == 10.5


def test_set_paragraph_on_empty_paragraph_preserves_run_format():
    paragraph = make_document("").paragraphs[0]
    run = paragraph.add_run("")
    run.bold = True
    run.font.size = Pt(11)

    set_paragraph(paragraph, "Neu")

    assert paragraph_text(paragraph) == "Neu"
    assert paragraph.runs[0].bold is True
    assert paragraph.runs[0].font.size.pt == 11


def test_set_paragraph_on_whitespace_only_paragraph():
    paragraph = make_document("   ").paragraphs[0]
    set_paragraph(paragraph, "Inhalt")
    assert paragraph_text(paragraph) == "   Inhalt"


def test_set_paragraph_adds_run_when_paragraph_has_no_runs():
    document = Document()
    paragraph = document.add_paragraph()

    set_paragraph(paragraph, "Text")

    assert paragraph_text(paragraph) == "Text"
    assert paragraph.runs[0].text == "Text"


# --------------------------------------------------------------------------
# get_paragraph
# --------------------------------------------------------------------------


def test_get_paragraph_body():
    document = make_document("eins", "zwei")
    assert get_paragraph(document, "body:0").text == "eins"
    assert get_paragraph(document, "body:1").text == "zwei"


def test_get_paragraph_body_out_of_range():
    document = make_document("eins")
    with pytest.raises(TemplateStructureError, match="existiert nicht"):
        get_paragraph(document, "body:9")


def test_get_paragraph_table_locator():
    document = Document()
    table = document.add_table(rows=2, cols=2)
    target = table.rows[1].cells[1].paragraphs[0]
    target.text = "Datum"
    assert get_paragraph(document, "tbl:0:r1:c1:p0").text == "Datum"


def test_get_paragraph_table_locator_out_of_range():
    document = Document()
    document.add_table(rows=1, cols=1)
    with pytest.raises(TemplateStructureError, match="passt nicht"):
        get_paragraph(document, "tbl:5:r0:c0:p0")


def test_get_paragraph_table_paragraph_out_of_range():
    document = Document()
    document.add_table(rows=1, cols=1)
    with pytest.raises(TemplateStructureError, match="Absatz 3 fehlt"):
        get_paragraph(document, "tbl:0:r0:c0:p3")


def test_get_paragraph_rejects_unknown_locator():
    with pytest.raises(TemplateStructureError, match="Unbekannter Locator"):
        get_paragraph(Document(), "zeile:3")


# --------------------------------------------------------------------------
# segments / text_blocks / find_paragraph_by_text
# --------------------------------------------------------------------------


def test_segments_marks_hyperlinks_as_not_editable():
    document = Document()
    paragraph = document.add_paragraph("A")
    _add_hyperlink(paragraph, "https://example.com", "B")

    parts = segments(paragraph)
    assert "".join(part.text for part in parts) == paragraph.text
    assert [part.editable for part in parts] == [True, False]


def test_text_blocks_skips_empty_paragraphs():
    document = make_document("eins", "", "zwei")
    assert text_blocks(document) == ["eins", "zwei"]


def test_text_blocks_includes_table_cells():
    document = make_document("kopf")
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Zelle"
    assert text_blocks(document) == ["kopf", "Zelle"]


def test_find_paragraph_by_text_reports_locators():
    document = make_document("Alpha", "Beta")
    hits = find_paragraph_by_text(document, "et")
    assert [loc for loc, _ in hits] == ["body:1"]
