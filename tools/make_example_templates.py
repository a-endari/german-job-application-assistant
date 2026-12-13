# /// script
# requires-python = ">=3.10"
# dependencies = ["python-docx>=1.1"]
# ///
"""Generate the fictional example templates in examples/templates/.

The example documents mirror the structure the default slot map expects
(Anschreiben: body:1 recipient block, body:2 date line, body:4 Betreff,
body:5 salutation, body:7-12 body copy, body:14 closing, body:15 signature;
Lebenslauf: table 1, row 19, column 3, paragraph 2 holds the date).

All names, addresses and phone numbers are fictional.

Usage:
    uv run tools/make_example_templates.py
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

TARGET = Path(__file__).resolve().parent.parent / "examples" / "templates"

SENDER_LINES = [
    "Max Mustermann",
    "Servicetechniker Medizintechnik (M.Sc.)",
    "Musterstraße 12",
    "12345 Musterstadt",
    "+49 170 0000000",
    "max.mustermann@example.com",
]

BODY = [
    (
        "die Kombination aus technischer Fehlerdiagnose, Wartung und Prüfung "
        "medizinischer Geräte entspricht genau meinem beruflichen Schwerpunkt. "
        "Mit meiner Erfahrung im Service medizinischer Systeme möchte ich Ihr "
        "Serviceteam vor Ort unterstützen."
    ),
    (
        "In meiner bisherigen Tätigkeit als Service-Ingenieur war ich für die "
        "Inbetriebnahme, Wartung und Reparatur medizinischer Bildgebungssysteme "
        "verantwortlich. Zu meinen Aufgaben gehörten die systematische "
        "Fehleranalyse, der Austausch elektronischer Baugruppen sowie die "
        "Dokumentation aller Maßnahmen."
    ),
    (
        "Seit 2019 arbeite ich selbstständig im Bereich Medizintechnik und "
        "Systemintegration. Neben der technischen Instandhaltung gehören die "
        "Planung von Serviceeinsätzen und die Betreuung der Anwender zu meinem "
        "Alltag."
    ),
    (
        "Die Möglichkeit, mein Wissen auf weitere Gerätegruppen auszudehnen und "
        "mich in Ihre Prüfverfahren einzuarbeiten, finde ich besonders "
        "interessant. Ich arbeite mich gerne in neue Systeme ein."
    ),
    (
        "Ich bin deutschlandweit umzugsbereit und bringe die notwendige "
        "Reisebereitschaft für Außendiensteinsätze mit. Für ein erstes Gespräch "
        "stehe ich Ihnen gerne zur Verfügung."
    ),
    (
        "Ich freue mich darauf, Sie persönlich von meiner Motivation und meinen "
        "fachlichen Kenntnissen zu überzeugen."
    ),
]


def build_anschreiben(path: Path) -> None:
    document = Document()
    section = document.sections[0]
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2.0)
    section.top_margin = Cm(1.0)

    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for index, line in enumerate(SENDER_LINES):
        run = paragraph.add_run(line)
        run.font.size = Pt(10)
        run.bold = index == 0
        if index < len(SENDER_LINES) - 1:
            paragraph.add_run("\n").font.size = Pt(10)

    recipient = document.add_paragraph()
    recipient.add_run("\n")
    recipient.add_run("\ufeff")
    bold = recipient.add_run("Musterfirma Medizintechnik GmbH")
    bold.bold = True
    recipient.add_run("\n")
    recipient.add_run("Musterstraße 1")
    recipient.add_run("\n")
    recipient.add_run("12345 Musterstadt")

    date_line = document.add_paragraph()
    date_line.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    date_line.add_run(" Musterstadt, den 1. Januar 2026").font.size = Pt(10)

    spacer = document.add_paragraph()
    spacer.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    subject = document.add_paragraph()
    subject.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subject.add_run("Bewerbung als Servicetechniker Medizintechnik (m/w/d)").bold = True

    salutation = document.add_paragraph()
    salutation.add_run("\n").bold = True
    salutation.add_run("Sehr geehrte Damen und Herren,").font.size = Pt(10.5)

    document.add_paragraph()

    for text in BODY:
        body = document.add_paragraph()
        body.add_run(text).font.size = Pt(10.5)

    document.add_paragraph()

    closing = document.add_paragraph()
    closing.add_run("  ").font.size = Pt(10)
    closing.add_run("Mit freundlichen Grüßen").font.size = Pt(10)
    closing.add_run("\n").font.size = Pt(10)

    signature = document.add_paragraph()
    signature.add_run("  ").font.size = Pt(10)
    signature.add_run("         Max Mustermann").font.size = Pt(10)

    document.save(path)


EXPERIENCE = [
    (
        "Jan. 2020 – heute",
        "Servicetechniker Medizintechnik\nSelbstständig | Musterstadt",
        [
            "Wartung, Instandhaltung und Reparatur medizinischer Geräte in Kliniken.",
            "Fehleranalyse an Hard- und Software sowie Austausch von Baugruppen.",
            "Einweisung und Betreuung des medizinischen Fachpersonals.",
        ],
    ),
    (
        "März 2016 – Dez. 2019",
        "Service-Ingenieur Medizintechnik\nBeispiel Medical GmbH | Musterstadt",
        [
            "Inbetriebnahme und Service digitaler Bildgebungssysteme.",
            "Präventive Wartung und Dokumentation aller Einsätze.",
            "Anbindung der Systeme an Kliniknetzwerke (DICOM, PACS).",
        ],
    ),
]

SKILLS = [
    ("Medizintechnik:", "Bildgebung • Wartung • Fehlerdiagnose • Prüfverfahren"),
    ("IT und Systeme:", "DICOM • PACS • Netzwerke • Windows • Linux"),
    ("Sprachen:", "Deutsch (C1) • Englisch (C1) • Persisch (Muttersprache)"),
]


def build_lebenslauf(path: Path) -> None:
    document = Document()

    experience = document.add_table(rows=2 + len(EXPERIENCE) * 2, cols=3)
    experience.style = "Table Grid"

    header = experience.rows[0]
    header.cells[0].text = "Max Mustermann\nServicetechniker Medizintechnik (M.Sc.)"
    header.cells[1].text = "max.mustermann@example.com\n+49 170 0000000"
    header.cells[2].text = "Musterstadt | deutschlandweit umzugsbereit"

    experience.rows[1].cells[0].text = "BERUFSERFAHRUNG"

    row = 2
    for period, title, bullets in EXPERIENCE:
        experience.rows[row].cells[0].text = period
        experience.rows[row].cells[1].text = title
        row += 1
        experience.rows[row].cells[1].text = "\n".join(f"• {bullet}" for bullet in bullets)
        row += 1

    details = document.add_table(rows=20, cols=4)
    details.style = "Table Grid"
    details.rows[0].cells[0].text = "AUSBILDUNG"
    details.rows[1].cells[0].text = "2012 – 2016"
    details.rows[1].cells[1].text = "Bachelor of Science, Medizintechnik"
    details.rows[2].cells[0].text = "KENNTNISSE"
    for index, (label, value) in enumerate(SKILLS, start=3):
        details.rows[index].cells[0].text = label
        details.rows[index].cells[1].text = value

    # The date line sits at tbl:1:r19:c3:p2 in the default slot map.
    signature_cell = details.rows[19].cells[3]
    signature_cell.paragraphs[0].text = ""
    signature_cell.add_paragraph("Max Mustermann")
    signature_cell.add_paragraph(" Musterstadt 01.01.2026")

    document.save(path)


def main() -> None:
    TARGET.mkdir(parents=True, exist_ok=True)
    build_anschreiben(TARGET / "Anschreiben_Muster.docx")
    build_lebenslauf(TARGET / "Lebenslauf_Basis.docx")
    print(f"geschrieben: {TARGET}")


if __name__ == "__main__":
    main()
