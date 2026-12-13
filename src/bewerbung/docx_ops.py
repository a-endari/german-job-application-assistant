"""Run-level text surgery on Word paragraphs.

The rule this module exists for: change text, never layout. A paragraph is a
list of runs, each with its own formatting. We locate a character span in the
paragraph, put the new text into the run that owns the span's first visible
character, and delete only the characters that were actually replaced. Every
other run - and therefore every font, size, bold flag, line break and tab -
stays exactly as it was.

Editability is checked first. A span that falls inside a hyperlink or an
unexpected XML structure raises :class:`UnsupportedParagraph` instead of
producing a document that only *looks* right.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from docx.document import Document as DocxDocument
from docx.text.hyperlink import Hyperlink
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from .errors import TemplateStructureError, UnsupportedParagraph

_BODY_LOC = re.compile(r"^body:(\d+)$")
_TABLE_LOC = re.compile(r"^tbl:(\d+):r(\d+):c(\d+):p(\d+)$")


#: Invisible characters that show up at line edges in hand-edited Word files.
ZERO_WIDTH = "\ufeff\u200b\u200c\u200d"


@dataclass(frozen=True)
class LineSpan:
    """A non-blank line inside a paragraph, with absolute character offsets."""

    start: int
    end: int
    text: str


@dataclass(frozen=True)
class Segment:
    """A text-bearing child of a paragraph, with its character offsets."""

    obj: Any
    text: str
    start: int
    end: int
    editable: bool

    def slice(self, start: int, end: int) -> str:
        return self.text[max(0, start - self.start) : max(0, end - self.start)]

    def overlaps(self, start: int, end: int) -> bool:
        return self.start < end and self.end > start


def segments(paragraph: Paragraph) -> list[Segment]:
    """Text segments in document order (runs and hyperlinks)."""
    result: list[Segment] = []
    position = 0
    for item in paragraph.iter_inner_content():
        text = item.text
        result.append(
            Segment(
                obj=item,
                text=text,
                start=position,
                end=position + len(text),
                editable=isinstance(item, Run),
            )
        )
        position += len(text)
    return result


def paragraph_text(paragraph: Paragraph) -> str:
    """Plain text assembled from the editable spine, not from ``Paragraph.text``.

    Kept separate so the offset arithmetic can never drift from what
    ``python-docx`` reports.
    """
    return "".join(segment.text for segment in segments(paragraph))


def nonblank_lines(paragraph: Paragraph) -> list[LineSpan]:
    """Every non-empty line of a paragraph, with absolute offsets.

    Word stores a manual line break (Shift+Enter) as a break character inside a
    run, which ``Run.text`` renders as ``\\n``. Recipient blocks and signature
    areas are built that way, so line-level addressing is what preserves the
    bold company name while replacing only the street line below it.

    Leading/trailing whitespace and zero-width characters are excluded from the
    span, so replacing a line never swallows the invisible characters that hold
    the template's spacing together.
    """
    text = paragraph_text(paragraph)
    spans: list[LineSpan] = []
    offset = 0
    for raw in text.split("\n"):
        left = 0
        right = len(raw)
        while left < right and (raw[left].isspace() or raw[left] in ZERO_WIDTH):
            left += 1
        while right > left and (raw[right - 1].isspace() or raw[right - 1] in ZERO_WIDTH):
            right -= 1
        if right > left:
            spans.append(LineSpan(offset + left, offset + right, raw[left:right]))
        offset += len(raw) + 1
    return spans


def _spine(paragraph: Paragraph) -> list[Segment]:
    segs = segments(paragraph)
    if "".join(seg.text for seg in segs) != paragraph.text:
        raise UnsupportedParagraph(
            "Absatz enthält Text, den dieses Werkzeug nicht sicher bearbeiten kann "
            "(z. B. Inhaltssteuerelement). Der Absatz bleibt unverändert."
        )
    return segs


def replace_span(paragraph: Paragraph, start: int, end: int, new: str) -> None:
    """Replace ``paragraph_text(paragraph)[start:end]`` with ``new``.

    Formatting of the run that owns the first visible character of the span is
    preserved. Runs that only overlap at the edges keep their untouched prefix
    or suffix.
    """
    if start >= end:
        raise ValueError(f"replace_span braucht start < end (start={start}, end={end})")

    segs = _spine(paragraph)
    total = sum(len(seg.text) for seg in segs)
    start = max(0, min(start, total))
    end = max(start, min(end, total))
    if start == end:
        raise ValueError("Span liegt außerhalb des Absatzes")

    overlapping = [seg for seg in segs if seg.overlaps(start, end)]
    if not overlapping:
        raise UnsupportedParagraph("Der zu ersetzende Text liegt nicht in einem bearbeitbaren Run.")
    locked = [seg for seg in overlapping if not seg.editable]
    if locked:
        raise UnsupportedParagraph(
            "Der zu ersetzende Text liegt in einem Hyperlink. Bitte den Link in der "
            "Vorlage in normalen Text umwandeln."
        )

    donor = next(
        (seg for seg in overlapping if seg.slice(start, end).strip()),
        overlapping[0],
    )

    before = donor.text[: max(0, start - donor.start)]
    after = donor.text[max(0, end - donor.start) :] if end > donor.start else donor.text
    donor.obj.text = before + new + after

    for seg in overlapping:
        if seg is donor:
            continue
        if seg.start >= start and seg.end <= end:
            seg.obj.text = ""
        elif seg.start < start < seg.end <= end:
            seg.obj.text = seg.text[: start - seg.start]
        elif start <= seg.start < end < seg.end:
            seg.obj.text = seg.text[end - seg.start :]


def set_paragraph(paragraph: Paragraph, new: str) -> None:
    """Replace the visible text of a paragraph.

    Leading and trailing whitespace runs are kept, because manual line breaks at
    the edges are how the templates create vertical spacing.
    """
    text = paragraph_text(paragraph)
    stripped = text.strip()

    if not stripped:
        editable = [seg for seg in segments(paragraph) if seg.editable]
        if editable:
            editable[0].obj.text = editable[0].text + new
        else:
            paragraph.add_run(new)
        return

    start = len(text) - len(text.lstrip())
    end = start + len(stripped)
    replace_span(paragraph, start, end, new)


def get_paragraph(document: DocxDocument, loc: str) -> Paragraph:
    """Resolve ``body:N`` or ``tbl:T:rR:cC:pP`` inside a document."""
    body_match = _BODY_LOC.match(loc)
    if body_match:
        index = int(body_match.group(1))
        paragraphs = document.paragraphs
        if index >= len(paragraphs):
            raise TemplateStructureError(
                f"Absatz {index} existiert nicht; das Dokument hat {len(paragraphs)} Absätze "
                f"(Locator {loc!r})."
            )
        return paragraphs[index]

    table_match = _TABLE_LOC.match(loc)
    if table_match:
        table_index, row_index, col_index, para_index = (int(g) for g in table_match.groups())
        try:
            table = document.tables[table_index]
            row = table.rows[row_index]
            cell = row.cells[col_index]
            paragraphs = cell.paragraphs
        except IndexError:
            raise TemplateStructureError(
                f"Locator {loc!r} passt nicht zur Vorlage (Tabellen/Absätze fehlen)."
            ) from None
        if para_index >= len(paragraphs):
            raise TemplateStructureError(
                f"Locator {loc!r}: Absatz {para_index} fehlt in der Zelle "
                f"({len(paragraphs)} vorhanden)."
            )
        return paragraphs[para_index]

    raise TemplateStructureError(
        f"Unbekannter Locator {loc!r}; erwartet 'body:N' oder 'tbl:T:rR:cC:pP'."
    )


def text_blocks(document: DocxDocument) -> list[str]:
    """Non-empty paragraphs and table cells, merged cells only once."""
    blocks = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]

    seen = set()
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell._tc in seen:
                    continue
                seen.add(cell._tc)
                for paragraph in cell.paragraphs:
                    if paragraph.text.strip():
                        blocks.append(paragraph.text)
    return blocks


def find_paragraph_by_text(
    document: DocxDocument, needle: str, *, limit: int = 200
) -> list[tuple[str, Paragraph]]:
    """Diagnostic helper: every paragraph whose text contains ``needle``."""
    hits: list[tuple[str, Paragraph]] = []
    for index, paragraph in enumerate(document.paragraphs):
        if needle in paragraph.text:
            hits.append((f"body:{index}", paragraph))
            if len(hits) >= limit:
                return hits
    for table_index, table in enumerate(document.tables):
        for row_index, row in enumerate(table.rows):
            for col_index, cell in enumerate(row.cells):
                for para_index, paragraph in enumerate(cell.paragraphs):
                    if needle in paragraph.text:
                        hits.append(
                            (
                                f"tbl:{table_index}:r{row_index}:c{col_index}:p{para_index}",
                                paragraph,
                            )
                        )
                        if len(hits) >= limit:
                            return hits
    return hits


__all__ = [
    "ZERO_WIDTH",
    "Hyperlink",
    "LineSpan",
    "Paragraph",
    "Segment",
    "find_paragraph_by_text",
    "get_paragraph",
    "nonblank_lines",
    "paragraph_text",
    "replace_span",
    "segments",
    "set_paragraph",
    "text_blocks",
]
