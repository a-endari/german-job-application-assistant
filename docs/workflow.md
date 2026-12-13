# Workflow and the AI contract

The tool is deterministic. Everything that requires judgement — reading a job
ad, researching a company, writing German prose, estimating a salary — is done
by an assistant or by the user. The boundary is one JSON file.

Before writing for a candidate, read their context once:
`00_Base/profile.md` (career facts, language level, relocation constraints,
writing preferences) and `bewerbung text lebenslauf` (the authoritative CV).
`profile.json` is the machine-readable configuration; `profile.md` is the
assistant's background. Never treat one as a substitute for the other.

```text
job ad ──► assistant: research, letter, salary ──► content.json
                                                      │
                                                      ▼
                                          bewerbung fill / pdf / status
```

## The loop

1. `bewerbung profile` checks the data directory, both profile files and both
   templates. It writes nothing.
2. `bewerbung new …` creates the folder and a pre-filled `content.json`.
3. The user or assistant saves the ad into `job.md` and writes `notes.md`
   (company research with sources, requirement coverage, salary sources).
4. The assistant edits `content.json` only.
5. `bewerbung fill "<folder>" --check` validates without writing.
6. `bewerbung fill "<folder>"` renders the documents and `email.md`.
7. `bewerbung pdf "<folder>"` exports both PDFs.
8. The user looks at the PDF (at least once) and sends the application.
9. `bewerbung status "<folder>" --gesendet email|portal|post`.
10. `bewerbung list` shows due follow-ups after 10 days.

## `content.json` schema

```json
{
  "meta": {
    "firma": "Beispiel Medizintechnik GmbH",
    "titel": "Servicetechniker Medizintechnik (m/w/d)",
    "kennziffer": "12345",
    "datum": "2026-12-13",
    "ort": "Musterstadt",
    "ansprechpartner": "Frau Beispiel",
    "empfaenger_email": "bewerbung@example.com",
    "kanal": "email"
  },
  "anschreiben": {
    "empfaenger_firma": "Beispiel Medizintechnik GmbH",
    "empfaenger_strasse": "Beispielweg 7",
    "empfaenger_ort": "12345 Musterstadt",
    "ort_datum_lang": "Musterstadt, den 13. Dezember 2026",
    "betreff": "Bewerbung als Servicetechniker Medizintechnik (m/w/d)",
    "anrede": "Sehr geehrte Frau Beispiel,",
    "absatz_1": "…",
    "absatz_2": "…",
    "absatz_3": "…",
    "absatz_4": "…",
    "absatz_5": "…",
    "absatz_6": "…",
    "gruss": "Mit freundlichen Grüßen",
    "signatur": "Max Mustermann"
  },
  "lebenslauf": {
    "ort_datum": "Musterstadt 13.12.2026"
  },
  "email": {
    "betreff": "Bewerbung als … – Max Mustermann",
    "text": "Sehr geehrte Frau Beispiel,\n\n…"
  },
  "gehalt": {
    "von": 46000,
    "bis": 56000,
    "mittel": 51000,
    "quelle": "StepStone Gehaltsreport 2026",
    "hinweis": "Schätzung, keine Zusage."
  }
}
```

Field rules:

- `anschreiben.*` and `lebenslauf.*` are strings. A single-line field
  (`empfaenger_*`, `ort_datum_lang`, `anrede`, `gruss`, `signatur`) must not
  contain `\n`.
- `ort_datum_lang` is the complete date line, city included, in German long
  form: `"Musterstadt, den 13. Dezember 2026"`.
- `ort_datum` is the complete CV date line: `"Musterstadt 13.12.2026"`.
- `email` is optional. If both `betreff` and `text` are empty, no `email.md`
  is written.
- `gehalt` is optional and never enters the documents. It is displayed by
  `fill` for the user.
- Unknown keys inside `anschreiben`/`lebenslauf` produce a warning (usually a
  typo); missing or non-string keys produce an error and stop the run.

## What the assistant must not do

- **Do not edit `.docx` files directly.** No python-docx scripts, no unzipping
  and patching XML, no text conversion. Only `bewerbung fill` writes Word
  files.
- **Do not invent experience, employers, dates or skills.** Everything in the
  letter must be traceable to the CV template text (`bewerbung text
  lebenslauf`), `profile.json` or `00_Base/profile.md`.
- **Do not rewrite the CV or the Anschreiben template.** They are the
  stylistic and factual reference; only the date fields are updated by `fill`.
- **Do not invent company facts.** They belong in `notes.md` with a URL.
- **Do not put the salary estimate in the letter** unless the ad explicitly
  asks for a salary expectation.
- **Do not "improve" the layout.** No new paragraphs, no extra headings, no
  bullet lists in the letter. Six body paragraphs, same architecture.

## The letter's six paragraphs

The default template has six body paragraphs with fixed functions:

1. Hook — why this job, this company.
2. Proof — concrete previous role, systems, responsibilities.
3. Continuity — breadth, self-employment, adjacent experience.
4. Learning + company link — why this team, what to learn.
5. Location, relocation, availability.
6. Closing.

`absatz_1` starts lowercase because it continues the salutation. Paragraphs 5
and 6 usually stay unchanged. Never start with "Hiermit bewerbe ich mich".

## Follow-ups

`status.json` is written by `bewerbung status`:

```json
{
  "gesendet_am": "2026-12-13",
  "kanal": "email",
  "followup_erledigt": "2026-12-27",
  "notizen": [{"datum": "2026-12-13", "text": "Unterlagen per E-Mail gesendet."}]
}
```

A follow-up is due 10 days after sending. `bewerbung list` prints it until
`--followup-erledigt` is recorded. Sending again clears the completion and
starts a new cycle.

## Using the assistant

The repository ships an [OpenCode](https://opencode.ai) skill in
`skills/bewerbung/`. It contains the prompt, the German style rules and the
salary research guide. It calls the installed `bewerbung` command; the CLI is
the only writer of documents.
