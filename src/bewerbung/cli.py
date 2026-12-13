"""Command line interface. Thin by design: parse, call, report.

No document logic lives here. Every command resolves paths, calls one library
function and formats the result.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from docx import Document

from . import __version__
from . import applications as apps
from . import documents as docs
from . import layout as layout_mod
from . import pdf as pdf_mod
from .config import (
    OPTIONAL_PROFILE_DEFAULTS,
    REQUIRED_PROFILE_KEYS,
    Paths,
    front_matter_keys,
    load_profile,
    resolve_home,
    template_path,
)
from .docx_ops import get_paragraph, text_blocks
from .errors import BewerbungError, ContentError
from .util import parse_iso_date

# --------------------------------------------------------------------------
# Formatting helpers
# --------------------------------------------------------------------------


def _print_report(report: docs.FillReport) -> None:
    for target in report.written:
        print(f"  {target.name:<18} geschrieben")
    if report.email_path is not None:
        state = "geschrieben" if report.email_written else "unverändert (manuell bearbeitet)"
        print(f"  {report.email_path.name:<18} {state}")
    for warning in report.warnings:
        print(f"  WARNUNG: {warning}")


def _salary_line(content: dict) -> str | None:
    salary = content.get("gehalt") or {}
    low, high = salary.get("von"), salary.get("bis")
    if not low and not high:
        return None
    middle = salary.get("mittel")
    source = salary.get("quelle") or "ohne Quelle"
    parts = [f"{low or '?'}–{high or '?'} €", f"Mittel {middle} €" if middle else "", source]
    return "Gehalt (Schätzung): " + " · ".join(part for part in parts if part)


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------


def cmd_new(args: argparse.Namespace, paths: Paths) -> int:
    profile = load_profile(paths)
    day = parse_iso_date(args.datum) if args.datum else date.today()
    folder = apps.create_application(
        paths,
        profile,
        firma=args.firma,
        titel=args.titel,
        kennziffer=args.kennziffer,
        quelle=args.quelle,
        url=args.url,
        day=day,
    )
    print(folder)
    print()
    print("Angelegt. Nächste Schritte:")
    print(f"  1. Anzeige einfügen:  {folder / 'job.md'}")
    print(f"  2. Texte eintragen:   {folder / 'content.json'}")
    print(f'  3. Erzeugen:          bewerbung fill "{folder}"')
    return 0


def cmd_fill(args: argparse.Namespace, paths: Paths) -> int:
    profile = load_profile(paths)
    folder = apps.find_application(paths, args.ordner)
    report = docs.fill(
        folder,
        paths,
        profile,
        force=args.force,
        accept_layout=args.accept_layout,
        check_only=args.check,
    )

    if args.check:
        print(f"OK — alle Felder passen zur Vorlage ({folder.name}).")
        for warning in report.warnings:
            print(f"  WARNUNG: {warning}")
        return 0

    print(f"Bewerbung: {folder.name}")
    _print_report(report)

    content = docs.load_content(folder)
    salary = _salary_line(content)
    if salary:
        print(salary)
    print(f'Nächster Schritt: bewerbung pdf "{folder}"')
    return 0


def cmd_pdf(args: argparse.Namespace, paths: Paths) -> int:
    folder = apps.find_application(paths, args.ordner)
    sources = [folder / docs.TARGET_NAMES[key] for key in layout_mod.DOCUMENT_KEYS]
    sources = [source for source in sources if source.exists()]
    if not sources:
        raise BewerbungError(f"Keine .docx in {folder} — zuerst 'bewerbung fill' ausführen")

    failures: list[str] = []
    for source in sources:
        try:
            result = pdf_mod.convert_document(source, source.with_suffix(".pdf"), force=args.force)
        except BewerbungError as exc:
            failures.append(str(exc))
            continue

        if result.skipped:
            print(f"  {result.target.name:<18} aktuell")
            continue

        pages = f"{result.pages} Seite(n)" if result.pages is not None else "Seitenzahl unbekannt"
        print(f"  {result.target.name:<18} {result.size / 1024:.0f} KB, {pages} ({result.backend})")
        if result.pages is not None and result.pages > 1 and source.name.startswith("Anschreiben"):
            print("    WARNUNG: Anschreiben ist länger als eine Seite")

    if failures:
        raise BewerbungError("PDF-Konvertierung fehlgeschlagen:\n" + "\n".join(failures))
    return 0


def cmd_text(args: argparse.Namespace, paths: Paths) -> int:
    profile = load_profile(paths)
    path = template_path(paths, profile, args.dokument)
    for block in text_blocks(Document(str(path))):
        print(block)
    return 0


def cmd_inspect(args: argparse.Namespace, paths: Paths) -> int:
    path = Path(args.datei).expanduser()
    if not path.exists():
        raise BewerbungError(f"Datei nicht gefunden: {path}")
    document = Document(str(path))

    for index, paragraph in enumerate(document.paragraphs):
        print(f"body:{index}: {paragraph.text!r}")
        if args.runs:
            for run_index, run in enumerate(paragraph.runs):
                flags = [name for name in ("bold", "italic", "underline") if getattr(run, name)]
                detail = ",".join(flags) or "-"
                print(f"    run{run_index} [{detail}] {run.text!r}")

    seen = set()
    for table_index, table in enumerate(document.tables):
        for row_index, row in enumerate(table.rows):
            for col_index, cell in enumerate(row.cells):
                if cell._tc in seen:
                    continue
                seen.add(cell._tc)
                for para_index, paragraph in enumerate(cell.paragraphs):
                    if paragraph.text.strip():
                        loc = f"tbl:{table_index}:r{row_index}:c{col_index}:p{para_index}"
                        print(f"{loc}: {paragraph.text!r}")
    return 0


def cmd_status(args: argparse.Namespace, paths: Paths) -> int:
    folder = apps.find_application(paths, args.ordner)
    if not (args.gesendet or args.notiz or args.followup_erledigt):
        raise BewerbungError(
            "Nichts zu ändern. Optionen: --gesendet email|portal|post|sonstiges, "
            "--notiz TEXT, --followup-erledigt"
        )
    status = apps.update_status(
        folder,
        gesendet=args.gesendet,
        notiz=args.notiz,
        followup_done=args.followup_erledigt,
    )
    print(json.dumps(status, indent=2, ensure_ascii=False))
    return 0


def cmd_list(args: argparse.Namespace, paths: Paths) -> int:
    today = date.today()
    entries = apps.iter_applications(paths)

    if args.json:
        payload = []
        for app in entries:
            payload.append(
                {
                    "nummer": app.number,
                    "ordner": str(app.folder),
                    "firma": app.firma,
                    "titel": app.titel,
                    "gesendet_am": app.status.get("gesendet_am"),
                    "kanal": app.status.get("kanal"),
                    "followup_am": app.followup_date.isoformat() if app.followup_date else None,
                    "followup_erledigt": app.status.get("followup_erledigt"),
                    "followup_faellig": app.followup_due(today),
                }
            )
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    if not entries:
        print(f"Noch keine Bewerbungen in {paths.home}")
        return 0

    for app in sorted(entries, key=lambda item: (item.folder.parent.name, item.number, item.name)):
        sent = app.sent_on.isoformat() if app.sent_on else "—"
        channel = app.status.get("kanal") or "-"
        line = f"{app.folder.parent.name}/{app.name}  |  {app.firma} — {app.titel}  |  gesendet: {sent} ({channel})"
        if app.followup_due(today):
            assert app.followup_date is not None
            overdue = (today - app.followup_date).days
            line += f"  |  FOLLOW-UP FÄLLIG seit {app.followup_date.isoformat()} ({overdue} Tage)"
        elif app.followup_done_on is not None:
            line += f"  |  Follow-up erledigt {app.followup_done_on.isoformat()}"
        print(line)
    return 0


def _file_size(path: Path) -> str:
    size = path.stat().st_size
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"
    return f"{size / 1024:.1f} KB"


def cmd_profile(args: argparse.Namespace, paths: Paths) -> int:
    """Read-only check: data directory, profile files and master templates."""
    profile = load_profile(paths)

    templates: dict[str, dict[str, object]] = {}
    for doc_key in layout_mod.DOCUMENT_KEYS:
        path = template_path(paths, profile, doc_key)
        templates[doc_key] = {
            "path": str(path),
            "bytes": path.stat().st_size,
        }

    extra_keys = sorted(
        set(profile.data) - set(REQUIRED_PROFILE_KEYS) - set(OPTIONAL_PROFILE_DEFAULTS)
    )
    markdown_keys = front_matter_keys(profile.markdown)
    payload = {
        "home": str(paths.home),
        "profile_json": {
            "path": str(profile.path),
            "required_keys": list(REQUIRED_PROFILE_KEYS),
            "required_present": True,
            "extra_keys": extra_keys,
        },
        "profile_markdown": {
            "path": str(paths.profile_md_path),
            "loaded": profile.markdown_path is not None,
            "bytes": len(profile.markdown.encode("utf-8")),
            "front_matter_keys": markdown_keys,
        },
        "templates": templates,
    }

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print(f"Datenverzeichnis: {paths.home}")
    extra = f" · Zusatzfelder: {', '.join(extra_keys)}" if extra_keys else ""
    print(f"profile.json:     OK  {profile.path}{extra}")

    if profile.markdown_path is None:
        print(f"profile.md:       fehlt (optional)  {paths.profile_md_path}")
    else:
        keys = f" · Front-Matter: {', '.join(markdown_keys)}" if markdown_keys else ""
        size = _file_size(profile.markdown_path)
        print(f"profile.md:       OK  {profile.markdown_path} ({size}{keys})")

    for doc_key, info in templates.items():
        path = Path(str(info["path"]))
        print(f"{doc_key.capitalize():<17} OK  {path} ({_file_size(path)})")
    return 0


def cmd_layout(args: argparse.Namespace, paths: Paths) -> int:
    profile = load_profile(paths)
    folder = apps.find_application(paths, args.ordner)
    layout = layout_mod.load_layout(folder)
    if layout is None:
        raise ContentError(f"Kein layout.json in {folder}")

    for doc_key in layout_mod.DOCUMENT_KEYS:
        path = template_path(paths, profile, doc_key)
        document = Document(str(path))
        print(f"[{doc_key}] {path.name}")
        for slot in layout_mod.slots_for(layout, doc_key):
            paragraph = get_paragraph(document, slot.loc)
            status = "OK" if layout_mod.check_slot(slot, paragraph) is None else "ABWEICHUNG"
            print(f"  {slot.key:<20} {slot.loc:<24} {status}")
    return 0


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bewerbung",
        description="Werkzeugkette für deutsche Bewerbungen: Ordner, DOCX, PDF, Status.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Beispiele:\n"
            '  bewerbung new --firma "SAP SE" --titel "Servicetechniker (m/w/d)"\n'
            '  bewerbung fill "001 - SAP SE - Servicetechniker - 2026-12-13"\n'
            '  bewerbung pdf  "001"\n'
            '  bewerbung status "001" --gesendet email\n'
            "  bewerbung profile\n"
            "  bewerbung list\n"
        ),
    )
    parser.add_argument("--home", help="Datenverzeichnis (Default: ~/Documents/Bewerbungen)")
    parser.add_argument("--version", action="version", version=f"bewerbung {__version__}")

    sub = parser.add_subparsers(dest="command", required=True)

    p_new = sub.add_parser("new", help="Bewerbungsordner anlegen")
    p_new.add_argument("--firma", required=True)
    p_new.add_argument("--titel", required=True)
    p_new.add_argument("--kennziffer", default="", help="Kennziffer aus dem Inserat")
    p_new.add_argument("--datum", default="", help="YYYY-MM-DD (Default: heute)")
    p_new.add_argument("--quelle", default="", help="z. B. StepStone, LinkedIn")
    p_new.add_argument("--url", default="")
    p_new.set_defaults(func=cmd_new)

    p_fill = sub.add_parser("fill", help="content.json in die DOCX-Dateien schreiben")
    p_fill.add_argument("ordner", help="Ordnername, Nummer oder Pfad")
    p_fill.add_argument("--check", action="store_true", help="nur prüfen, nichts schreiben")
    p_fill.add_argument(
        "--force", action="store_true", help="manuell bearbeitete DOCX überschreiben"
    )
    p_fill.add_argument(
        "--accept-layout",
        action="store_true",
        help="layout.json neu aus der aktuellen Vorlage aufnehmen",
    )
    p_fill.set_defaults(func=cmd_fill)

    p_pdf = sub.add_parser("pdf", help="PDFs erzeugen")
    p_pdf.add_argument("ordner")
    p_pdf.add_argument("--force", action="store_true", help="auch aktuelle PDFs neu erzeugen")
    p_pdf.set_defaults(func=cmd_pdf)

    p_text = sub.add_parser("text", help="Klartext einer Vorlage ausgeben")
    p_text.add_argument("dokument", choices=list(layout_mod.DOCUMENT_KEYS))
    p_text.set_defaults(func=cmd_text)

    p_profile = sub.add_parser("profile", help="Datenverzeichnis, Profil und Vorlagen prüfen")
    p_profile.add_argument("--json", action="store_true", help="maschinenlesbare Ausgabe")
    p_profile.set_defaults(func=cmd_profile)

    p_inspect = sub.add_parser("inspect", help="Absätze/Zeilen einer DOCX mit Locator anzeigen")
    p_inspect.add_argument("datei")
    p_inspect.add_argument("--runs", action="store_true", help="auch Runs und Formatierung")
    p_inspect.set_defaults(func=cmd_inspect)

    p_layout = sub.add_parser("layout", help="Slot-Zuordnung einer Bewerbung prüfen")
    p_layout.add_argument("ordner")
    p_layout.set_defaults(func=cmd_layout)

    p_status = sub.add_parser("status", help="Status einer Bewerbung ändern")
    p_status.add_argument("ordner")
    p_status.add_argument(
        "--gesendet", choices=["email", "portal", "post", "sonstiges"], default=""
    )
    p_status.add_argument("--notiz", default="")
    p_status.add_argument("--followup-erledigt", action="store_true")
    p_status.set_defaults(func=cmd_status)

    p_list = sub.add_parser("list", help="Alle Bewerbungen und Follow-ups")
    p_list.add_argument("--json", action="store_true")
    p_list.set_defaults(func=cmd_list)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    paths = resolve_home(args.home)

    try:
        return int(args.func(args, paths) or 0)
    except BewerbungError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
