"""Applying ``content.json`` to the Word documents.

The contract:

1. everything is validated before a single byte is written;
2. both documents are rendered into temporary files and re-opened to verify
   the result;
3. only then are the final files replaced, atomically;
4. files that a human edited by hand are never overwritten silently.

A failed run therefore leaves the previous state exactly as it was.
"""

from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from docx import Document

from . import layout as layout_mod
from .config import Paths, Profile, template_path
from .docx_ops import get_paragraph, nonblank_lines, paragraph_text, replace_span, set_paragraph
from .email import render_email
from .errors import (
    ContentError,
    FieldProblem,
    FillValidationError,
    ManualEditError,
    TemplateStructureError,
    UnsupportedParagraph,
)
from .util import read_json, sha256_file, write_json

STATE_FILENAME = ".fill-state.json"
TARGET_NAMES = {"anschreiben": "Anschreiben.docx", "lebenslauf": "Lebenslauf.docx"}
LONG_SLOT = re.compile(r"^absatz_\d+$")
LONG_DATE = re.compile(r"\d{1,2}\.\s+[A-ZÄÖÜ][a-zäöüß]+\s+\d{4}")
SHORT_DATE = re.compile(r"\d{1,2}\.\d{1,2}\.\d{4}")


@dataclass
class PreparedDocument:
    doc_key: str
    source: Path
    target: Path
    document: Any
    expected: list[tuple[str, str, int | None, str]] = field(default_factory=list)


@dataclass
class FillReport:
    folder: Path
    written: list[Path] = field(default_factory=list)
    unchanged: list[Path] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    email_path: Path | None = None
    email_written: bool = False


# --------------------------------------------------------------------------
# content.json
# --------------------------------------------------------------------------


def load_content(folder: Path) -> dict[str, Any]:
    path = Path(folder) / "content.json"
    data = read_json(path)
    if not isinstance(data, dict):
        raise ContentError(f"{path}: erwartet wird ein JSON-Objekt")
    return data


def validate_content(
    content: dict[str, Any],
    slots_by_doc: dict[str, list[layout_mod.Slot]],
) -> tuple[list[FieldProblem], list[str]]:
    """Schema check without touching any document."""
    problems: list[FieldProblem] = []
    warnings: list[str] = []

    for doc_key, slots in slots_by_doc.items():
        values = content.get(doc_key)
        if not isinstance(values, dict):
            problems.append(FieldProblem(doc_key, "-", "Abschnitt fehlt oder ist kein JSON-Objekt"))
            continue

        known = {slot.key for slot in slots}
        for slot in slots:
            if slot.key not in values:
                problems.append(FieldProblem(doc_key, slot.key, "fehlt in content.json"))
                continue
            value = values[slot.key]
            if not isinstance(value, str):
                problems.append(
                    FieldProblem(
                        doc_key, slot.key, f"muss ein String sein, ist {type(value).__name__}"
                    )
                )
            elif not value.strip() and slot.key not in layout_mod.LOCKED_SLOTS:
                warnings.append(f"{doc_key}.{slot.key}: leer")

        for unknown in sorted(set(values) - known):
            warnings.append(f"{doc_key}.{unknown}: unbekanntes Feld — wird ignoriert (Tippfehler?)")

    email = content.get("email")
    if email is not None and not isinstance(email, dict):
        problems.append(FieldProblem("email", "-", "muss ein JSON-Objekt sein"))

    return problems, warnings


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------


def _apply_slot(paragraph, slot: layout_mod.Slot, new: str) -> None:
    span = layout_mod.locate_span(paragraph, slot)
    if span is None:
        raise TemplateStructureError(
            f"Zeile {slot.line} existiert nicht mehr in {slot.loc} "
            f"({len(nonblank_lines(paragraph))} nicht-leere Zeilen)"
        )
    if slot.is_paragraph:
        set_paragraph(paragraph, new)
    else:
        if "\n" in new:
            raise ContentError("Ein einzelnes Feld darf keinen Zeilenumbruch enthalten")
        start, end = span
        replace_span(paragraph, start, end, new)


def prepare_document(
    doc_key: str,
    source: Path,
    target: Path,
    values: dict[str, str],
    slots: list[layout_mod.Slot],
) -> tuple[PreparedDocument | None, list[FieldProblem], list[str]]:
    """Validate and apply every slot in memory. No file is written here."""
    problems: list[FieldProblem] = []
    warnings: list[str] = []
    document = Document(str(source))

    # Phase 1: verify every slot against the baselined layout.
    pending: list[tuple[layout_mod.Slot, str]] = []
    for slot in slots:
        try:
            paragraph = get_paragraph(document, slot.loc)
        except TemplateStructureError as exc:
            problems.append(FieldProblem(doc_key, slot.key, str(exc)))
            continue

        mismatch = layout_mod.check_slot(slot, paragraph)
        if mismatch:
            problems.append(FieldProblem(doc_key, slot.key, mismatch))
            continue

        new = values.get(slot.key)
        if not isinstance(new, str):
            continue  # already reported by validate_content

        if slot.key in layout_mod.LOCKED_SLOTS and new != slot.expect:
            warnings.append(
                f"{doc_key}.{slot.key}: geändert ({slot.expect!r} -> {new!r}). "
                "Absenderangaben bitte prüfen."
            )
        if LONG_SLOT.match(slot.key) and len(slot.expect.strip()) > 40:
            ratio = len(new.strip()) / max(1, len(slot.expect.strip()))
            if ratio < 0.6 or ratio > 1.6:
                warnings.append(
                    f"{doc_key}.{slot.key}: {len(new.strip())} statt "
                    f"{len(slot.expect.strip())} Zeichen ({ratio:.0%}) — "
                    "Seitenumbruch möglich"
                )
        if slot.key == "ort_datum_lang" and not LONG_DATE.search(new):
            warnings.append(f"{doc_key}.{slot.key}: kein deutsches Langdatum erkannt ({new!r})")
        if slot.key == "ort_datum" and not SHORT_DATE.search(new):
            warnings.append(f"{doc_key}.{slot.key}: kein Datum im Format TT.MM.JJJJ ({new!r})")

        pending.append((slot, new))

    if problems:
        return None, problems, warnings

    # Phase 2: apply. verify_slots() below is the authority on success.
    prepared = PreparedDocument(doc_key=doc_key, source=source, target=target, document=document)
    for slot, new in pending:
        paragraph = get_paragraph(document, slot.loc)
        try:
            _apply_slot(paragraph, slot, new)
        except (TemplateStructureError, UnsupportedParagraph, ContentError) as exc:
            problems.append(FieldProblem(doc_key, slot.key, str(exc)))
            continue
        prepared.expected.append((slot.loc, slot.mode, slot.line, new))

    if problems:
        return None, problems, warnings
    return prepared, [], warnings


def structure_signature(document) -> tuple[Any, ...]:
    """Layout facts that must not change while editing text."""
    return (
        len(document.paragraphs),
        tuple((len(table.rows), len(table.columns)) for table in document.tables),
        tuple(
            (section.page_width, section.page_height, section.left_margin, section.right_margin)
            for section in document.sections
        ),
    )


def verify_slots(document, prepared: PreparedDocument) -> list[str]:
    """Re-read every edited slot from a saved document. Returns failures."""
    failures: list[str] = []
    for loc, mode, line, expected in prepared.expected:
        try:
            paragraph = get_paragraph(document, loc)
        except TemplateStructureError as exc:
            failures.append(f"{loc}: {exc}")
            continue
        text = paragraph_text(paragraph)
        if mode == layout_mod.PARAGRAPH:
            if expected not in text:
                failures.append(f"{loc}: erwartet {expected!r}, gefunden {text!r}")
        else:
            lines = nonblank_lines(paragraph)
            value = lines[line].text if line is not None and line < len(lines) else None
            if value != expected:
                failures.append(f"{loc} Zeile {line}: erwartet {expected!r}, gefunden {value!r}")
    return failures


def save_document(prepared: PreparedDocument, folder: Path) -> None:
    """Render to a temp file, verify it, then replace the target atomically."""
    target = Path(folder) / prepared.target.name
    before = structure_signature(prepared.document)

    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(folder))
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        prepared.document.save(str(tmp))

        check = Document(str(tmp))
        if structure_signature(check) != before:
            raise FillValidationError(
                [
                    FieldProblem(
                        prepared.doc_key,
                        "-",
                        "Dokumentstruktur hat sich beim Speichern verändert "
                        "(Absätze/Tabellen/Seitenränder) — nichts übernommen.",
                    )
                ]
            )
        failures = verify_slots(check, prepared)
        if failures:
            raise FillValidationError(
                [FieldProblem(prepared.doc_key, "-", failure) for failure in failures]
            )

        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)


# --------------------------------------------------------------------------
# Overwrite protection
# --------------------------------------------------------------------------


def load_state(folder: Path) -> dict[str, Any]:
    path = Path(folder) / STATE_FILENAME
    if not path.exists():
        return {}
    try:
        data = read_json(path)
    except ContentError:
        return {}
    return data if isinstance(data, dict) else {}


def save_state(folder: Path, state: dict[str, Any]) -> None:
    write_json(Path(folder) / STATE_FILENAME, state)


def _record(state: dict[str, Any], name: str, path: Path) -> None:
    state.setdefault("documents", {})[name] = {
        "sha256": sha256_file(path),
        "at": datetime.now().isoformat(timespec="seconds"),
    }


def overwrite_allowed(target: Path, template: Path, state: dict[str, Any]) -> bool:
    """True if ``target`` is either untouched or was written by this tool."""
    if not Path(target).exists():
        return True
    digest = sha256_file(target)
    if digest == sha256_file(template):
        return True
    recorded = (state.get("documents") or {}).get(Path(target).name, {}).get("sha256")
    return recorded == digest


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------


def ensure_layout(folder: Path, paths: Paths, profile: Profile) -> dict[str, Any]:
    """Load the folder's layout, creating it from the templates if missing."""
    existing = layout_mod.load_layout(folder)
    if existing is not None:
        return existing
    definitions = layout_mod.load_slot_definitions(paths.base)
    templates = {key: template_path(paths, profile, key) for key in layout_mod.DOCUMENT_KEYS}
    layout = layout_mod.baseline_layout(templates, definitions)
    layout_mod.save_layout(folder, layout)
    return layout


def fill(
    folder: Path,
    paths: Paths,
    profile: Profile,
    *,
    force: bool = False,
    accept_layout: bool = False,
    check_only: bool = False,
    today: date | None = None,
) -> FillReport:
    folder = Path(folder)
    report = FillReport(folder=folder)

    if accept_layout:
        definitions = layout_mod.load_slot_definitions(paths.base)
        templates = {key: template_path(paths, profile, key) for key in layout_mod.DOCUMENT_KEYS}
        layout_mod.save_layout(folder, layout_mod.baseline_layout(templates, definitions))

    layout = ensure_layout(folder, paths, profile)
    content = load_content(folder)

    slots_by_doc = {key: layout_mod.slots_for(layout, key) for key in layout_mod.DOCUMENT_KEYS}
    problems, warnings = validate_content(content, slots_by_doc)
    report.warnings.extend(warnings)

    prepared: dict[str, PreparedDocument] = {}
    for doc_key in layout_mod.DOCUMENT_KEYS:
        source = template_path(paths, profile, doc_key)
        target = folder / TARGET_NAMES[doc_key]
        doc_prepared, doc_problems, doc_warnings = prepare_document(
            doc_key,
            source,
            target,
            content.get(doc_key) or {},
            slots_by_doc[doc_key],
        )
        report.warnings.extend(doc_warnings)
        problems.extend(doc_problems)
        if doc_prepared is not None:
            prepared[doc_key] = doc_prepared

    if problems:
        raise FillValidationError(problems)

    if check_only:
        return report

    state = load_state(folder)
    blocked: list[str] = []
    for doc_prepared in prepared.values():
        if not overwrite_allowed(doc_prepared.target, doc_prepared.source, state) and not force:
            blocked.append(doc_prepared.target.name)
    if blocked:
        names = ", ".join(blocked)
        raise ManualEditError(
            f"{names} wurde nach der letzten Erzeugung von Hand bearbeitet.\n"
            "  Nichts wurde überschrieben. Entweder:\n"
            "    --force           Dokumente neu aus der Vorlage erzeugen (Änderungen gehen verloren)\n"
            "    oder die Änderung in 00_Base/ an der Vorlage vornehmen."
        )

    for doc_prepared in prepared.values():
        save_document(doc_prepared, folder)
        report.written.append(doc_prepared.target)
        _record(state, doc_prepared.target.name, doc_prepared.target)

    report.email_path, report.email_written = maybe_write_email(folder, content, state, force=force)
    save_state(folder, state)
    return report


def maybe_write_email(
    folder: Path, content: dict[str, Any], state: dict[str, Any], *, force: bool
) -> tuple[Path | None, bool]:
    """Write email.md unless a human edited it."""
    rendered = render_email(content)
    if rendered is None:
        return None, False

    path = Path(folder) / "email.md"
    if path.exists():
        current = path.read_text(encoding="utf-8")
        if current == rendered:
            return path, False
        recorded = (state.get("email") or {}).get("sha256")
        if recorded != sha256_file(path) and not force:
            return path, False
    path.write_text(rendered, encoding="utf-8")
    state["email"] = {
        "sha256": sha256_file(path),
        "at": datetime.now().isoformat(timespec="seconds"),
    }
    return path, True


__all__ = [
    "FillReport",
    "PreparedDocument",
    "TARGET_NAMES",
    "ensure_layout",
    "fill",
    "load_content",
    "load_state",
    "maybe_write_email",
    "overwrite_allowed",
    "prepare_document",
    "save_document",
    "structure_signature",
    "validate_content",
    "verify_slots",
]
