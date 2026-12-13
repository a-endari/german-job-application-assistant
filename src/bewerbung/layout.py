"""The slot map: which text lives where inside the two master templates.

Design note
-----------
The map does **not** contain placeholders such as ``{{FIRMA}}`` and it does not
contain any personal text. It only says *where* a field sits: a paragraph
(``body:7``) or a table cell paragraph (``tbl:1:r19:c3:p2``), and whether the
whole paragraph or one of its lines is replaced.

The expected text is baselined per application into ``layout.json`` when the
folder is created. ``fill`` compares the template against that baseline before
touching anything, so an edited template raises a clear error instead of
writing the address into the signature.

Two independent safety nets therefore:
  * a locator that no longer exists raises (nothing is written);
  * a locator that exists but now holds different text raises (nothing is
    written).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docx import Document

from .docx_ops import get_paragraph, nonblank_lines, paragraph_text
from .errors import ContentError, TemplateStructureError
from .util import read_json, write_json

LAYOUT_VERSION = 1
LAYOUT_FILENAME = "layout.json"
CUSTOM_SLOTS_FILENAME = "slots.json"

PARAGRAPH = "paragraph"
LINE = "line"

#: Default map, matching the example templates in ``examples/templates``.
#: No personal data, no placeholder tokens - only positions.
#:
#: Users with a different template can drop a ``00_Base/slots.json`` next to
#: their templates and override this map (see docs/configuration.md).
DEFAULT_SLOTS: dict[str, list[dict[str, Any]]] = {
    "anschreiben": [
        {"key": "empfaenger_firma", "loc": "body:1", "mode": LINE, "line": 0},
        {"key": "empfaenger_strasse", "loc": "body:1", "mode": LINE, "line": 1},
        {"key": "empfaenger_ort", "loc": "body:1", "mode": LINE, "line": 2},
        {"key": "ort_datum_lang", "loc": "body:2", "mode": LINE, "line": 0},
        {"key": "betreff", "loc": "body:4", "mode": PARAGRAPH, "line": None},
        {"key": "anrede", "loc": "body:5", "mode": LINE, "line": 0},
        {"key": "absatz_1", "loc": "body:7", "mode": PARAGRAPH, "line": None},
        {"key": "absatz_2", "loc": "body:8", "mode": PARAGRAPH, "line": None},
        {"key": "absatz_3", "loc": "body:9", "mode": PARAGRAPH, "line": None},
        {"key": "absatz_4", "loc": "body:10", "mode": PARAGRAPH, "line": None},
        {"key": "absatz_5", "loc": "body:11", "mode": PARAGRAPH, "line": None},
        {"key": "absatz_6", "loc": "body:12", "mode": PARAGRAPH, "line": None},
        {"key": "gruss", "loc": "body:14", "mode": LINE, "line": 0},
        {"key": "signatur", "loc": "body:15", "mode": LINE, "line": 0},
    ],
    "lebenslauf": [
        {"key": "ort_datum", "loc": "tbl:1:r19:c3:p2", "mode": PARAGRAPH, "line": None},
    ],
}

DOCUMENT_KEYS = tuple(DEFAULT_SLOTS)
LOCKED_SLOTS = frozenset({"signatur"})


@dataclass(frozen=True)
class Slot:
    key: str
    loc: str
    mode: str
    line: int | None
    expect: str

    @property
    def is_paragraph(self) -> bool:
        return self.mode == PARAGRAPH


def load_slot_definitions(paths_base: Path) -> dict[str, list[dict[str, Any]]]:
    """``00_Base/slots.json`` if present, else the built-in default map."""
    custom = Path(paths_base) / CUSTOM_SLOTS_FILENAME
    if not custom.exists():
        return DEFAULT_SLOTS

    data = read_json(custom)
    if not isinstance(data, dict):
        raise ContentError(
            f"{custom}: erwartet wird ein JSON-Objekt mit 'anschreiben'/'lebenslauf'"
        )

    result: dict[str, list[dict[str, Any]]] = {}
    for doc_key in DOCUMENT_KEYS:
        raw_slots = data.get(doc_key)
        if not isinstance(raw_slots, list) or not raw_slots:
            raise ContentError(f"{custom}: Abschnitt {doc_key!r} fehlt oder ist leer")
        entries: list[dict[str, Any]] = []
        for entry in raw_slots:
            if not isinstance(entry, dict):
                raise ContentError(f"{custom}: ungültiger Slot {entry!r}")
            try:
                key = str(entry["key"])
                loc = str(entry["loc"])
                mode = str(entry.get("mode", PARAGRAPH))
            except KeyError as exc:
                raise ContentError(f"{custom}: Feld {exc.args[0]!r} fehlt in {entry!r}") from None
            if mode not in (PARAGRAPH, LINE):
                raise ContentError(f"{custom}: unbekannter Modus {mode!r} für {key!r}")
            line = entry.get("line") if mode == LINE else None
            if mode == LINE and not isinstance(line, int):
                raise ContentError(f"{custom}: Slot {key!r} braucht eine ganzzahlige 'line'")
            entries.append({"key": key, "loc": loc, "mode": mode, "line": line})
        result[doc_key] = entries
    return result


def baseline_layout(
    templates: dict[str, Path],
    definitions: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Snapshot the current template text for every slot."""
    definitions = definitions or DEFAULT_SLOTS
    slots: dict[str, list[dict[str, Any]]] = {}

    for doc_key, doc_slots in definitions.items():
        template = templates[doc_key]
        document = Document(str(template))
        entries: list[dict[str, Any]] = []

        for definition in doc_slots:
            loc = str(definition["loc"])
            mode = str(definition["mode"])
            line = definition.get("line")
            try:
                paragraph = get_paragraph(document, loc)
            except TemplateStructureError as exc:
                raise TemplateStructureError(
                    f"Vorlage {template.name}: Slot {definition['key']!r} ({loc}) — {exc}"
                ) from None

            if mode == LINE:
                lines = nonblank_lines(paragraph)
                if not isinstance(line, int) or line >= len(lines):
                    raise TemplateStructureError(
                        f"Vorlage {template.name}: Slot {definition['key']!r} verlangt Zeile "
                        f"{line} in {loc}, dort gibt es aber {len(lines)} nicht-leere "
                        f"Zeile(n): {paragraph.text!r}"
                    )
                expect = lines[line].text
            else:
                expect = paragraph.text

            entries.append(
                {
                    "key": str(definition["key"]),
                    "loc": loc,
                    "mode": mode,
                    "line": line if mode == LINE else None,
                    "expect": expect,
                }
            )

        slots[doc_key] = entries

    return {"version": LAYOUT_VERSION, "slots": slots}


def load_layout(folder: Path) -> dict[str, Any] | None:
    path = Path(folder) / LAYOUT_FILENAME
    if not path.exists():
        return None
    data = read_json(path)
    if not isinstance(data, dict) or "slots" not in data:
        raise ContentError(f"{path} ist keine gültige Layout-Datei")
    return data


def save_layout(folder: Path, layout: dict[str, Any]) -> None:
    write_json(Path(folder) / LAYOUT_FILENAME, layout)


def slots_for(layout: dict[str, Any], doc_key: str) -> list[Slot]:
    """Typed slots of one document, with schema checks."""
    raw = (layout.get("slots") or {}).get(doc_key)
    if not raw:
        raise ContentError(f"layout.json enthält keine Slots für {doc_key!r}")

    slots: list[Slot] = []
    for entry in raw:
        try:
            slots.append(
                Slot(
                    key=str(entry["key"]),
                    loc=str(entry["loc"]),
                    mode=str(entry["mode"]),
                    line=entry.get("line"),
                    expect=str(entry["expect"]),
                )
            )
        except (KeyError, TypeError):
            raise ContentError(f"layout.json: unvollständiger Slot-Eintrag {entry!r}") from None

        slot = slots[-1]
        if slot.mode not in (PARAGRAPH, LINE):
            raise ContentError(f"layout.json: unbekannter Modus {slot.mode!r} für {slot.key!r}")
        if slot.mode == LINE and not isinstance(slot.line, int):
            raise ContentError(f"layout.json: Slot {slot.key!r} braucht eine ganzzahlige 'line'")

    keys = [slot.key for slot in slots]
    if len(set(keys)) != len(keys):
        raise ContentError(f"layout.json: doppelte Slot-Namen in {doc_key!r}")

    return slots


def locate_span(paragraph, slot: Slot) -> tuple[int, int] | None:
    """Character span a slot addresses, or ``None`` if it is out of range."""
    if slot.is_paragraph:
        return (0, len(paragraph_text(paragraph)))
    lines = nonblank_lines(paragraph)
    assert slot.line is not None
    if slot.line >= len(lines):
        return None
    line = lines[slot.line]
    return (line.start, line.end)


def current_value(paragraph, slot: Slot) -> str | None:
    span = locate_span(paragraph, slot)
    if span is None:
        return None
    start, end = span
    text = paragraph_text(paragraph)
    if slot.is_paragraph:
        return text
    return text[start:end]


def check_slot(slot: Slot, paragraph) -> str | None:
    """Return a problem description, or ``None`` when the slot is intact."""
    value = current_value(paragraph, slot)
    if value is None:
        lines = nonblank_lines(paragraph)
        return (
            f"Zeile {slot.line} existiert nicht in {slot.loc}; "
            f"gefunden: {[line.text for line in lines]!r}"
        )
    if value == slot.expect:
        return None
    return (
        "Vorlage weicht vom gespeicherten Layout ab.\n"
        f"    erwartet: {slot.expect!r}\n"
        f"    gefunden: {value!r}"
    )


__all__ = [
    "CUSTOM_SLOTS_FILENAME",
    "DEFAULT_SLOTS",
    "DOCUMENT_KEYS",
    "LAYOUT_FILENAME",
    "LAYOUT_VERSION",
    "LINE",
    "LOCKED_SLOTS",
    "PARAGRAPH",
    "Slot",
    "baseline_layout",
    "check_slot",
    "current_value",
    "load_layout",
    "load_slot_definitions",
    "locate_span",
    "save_layout",
    "slots_for",
]
