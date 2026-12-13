---
name: Bewerbung Deutschland
description: Create a complete German job application from a job ad — folder, tailored Anschreiben + Lebenslauf with formatting preserved, PDFs, German email, salary estimate, follow-up tracking. Use when the user says "bewirb mich", "Bewerbung", "Anschreiben", "apply for this job", or pastes a job ad.
---

# Bewerbung Deutschland

Turns one job ad into a ready-to-send application. The Word files are patched
by code, never rewritten by you, so font, spacing, alignment, tables, signature
and page breaks stay exactly as the user built them.

```bash
B=bewerbung        # installed console script; see the repository README
```

Data lives in `~/Documents/Bewerbungen` (`BEWERBUNG_HOME` or `--home`
overrides it):

```text
00_Base/      Anschreiben_Muster.docx · Lebenslauf_Basis.docx · profile.json
              profile.md (detailed candidate context, optional) · slots.json
<Jahr>/<NNN> - <Firma> - <Titel> - <YYYY-MM-DD>/
              job.md · job.pdf · notes.md · content.json · layout.json
              Anschreiben.docx/.pdf · Lebenslauf.docx/.pdf · email.md · status.json
```

## Hard rules

1. **Never edit a `.docx` yourself.** No python-docx freeform code, no unzip +
   XML editing, no `textutil`, no "just saving a copy". Only `$B fill` writes
   Word files. If `fill` cannot place a text, fix `content.json` or the slot
   map — never the document.
2. **Never invent experience.** Every skill, employer, year and number in the
   letter must appear in `$B text lebenslauf`, `00_Base/profile.md` or
   `00_Base/profile.json`. If the ad asks for something the CV lacks, either
   reflect genuine adjacent experience or leave it out. A German employer
   checks references.
3. **Never invent the job or the company.** Work only from the ad text the user
   pasted plus what you actually found in search results with a URL.
4. **One page for the Anschreiben.** Check the page count that `pdf` prints.
5. **Keep the skeleton.** Six body paragraphs, same order and function, same
   length. Rewrite the content, not the architecture.

## Workflow

### 0. Read the candidate context

```bash
$B profile                    # data dir, profile.json, profile.md, templates
$B text lebenslauf            # authoritative CV
```

Read `00_Base/profile.md` as well. It contains the candidate's real career
history, language level, relocation constraints and writing preferences. Use it
to decide what is true and what tone is realistic; use `profile.json` for
machine configuration. Never invent a fact that is absent from both.

### 1. Get the ad

Ask for the job ad text (paste), the company, the job title and the source URL.
Do not proceed on a guessed ad. Save the raw ad to `job.md` under a `## Inserat`
heading, verbatim, plus a short `## Eckdaten` block (Firma, Titel, Ort,
Ansprechpartner, Kennziffer, Gehalt im Inserat, Bewerbungsweg).

If the user has a PDF or screenshot, it goes to `job.pdf` in the same folder.
Do not try to scrape job boards headlessly — they block it. Ask instead.

### 2. Create the folder

```bash
$B new --firma "SAP SE" --titel "Servicetechniker Medizintechnik (m/w/d)" \
       --kennziffer "12345" --quelle StepStone --url "https://…"
```

Copy the printed folder path. If the folder already exists, use it and skip to
step 3. `new` copies both base documents and writes a pre-filled `content.json`
that already contains the current letter text. It does **not** write
`email.md`.

The folder can later be addressed by full name, number (`"001"`), fragment or
path — but a bare number is ambiguous if the same number exists in two years.

### 3. Research (short and cited)

Search the company: what they make, sites in Germany, size, recent news, the
products or systems named in the ad. Three to five findings with URLs are
enough. Write them to `notes.md` together with:

- the 5–8 requirements of the ad, ranked;
- a keyword coverage check: which requirements the CV already proves
  (quote the CV line) and which it does not;
- the two or three hooks worth using in the letter.

Never state a fact about the company that is not in `notes.md` with a source.

### 4. Salary estimate

Follow `references/gehalt-quellen.md`. Fill `gehalt` in `content.json` with
`von` / `bis` / `mittel` (gross € per year), `quelle` and `hinweis`. This is a
market estimate for the user, not a claim to put in the letter.

### 5. Write the letter

Read `references/anschreiben-regeln.md` before the first draft of a session.

Fill these keys in `content.json → anschreiben`:

| key | what goes in |
|---|---|
| `empfaenger_firma` / `_strasse` / `_ort` | recipient block, exactly as in the ad |
| `ort_datum_lang` | complete line, e.g. `Musterstadt, den 13. Dezember 2026` — never ISO |
| `betreff` | `Bewerbung als <Titel>` (+ `– Kennziffer <Nr.>` if the ad gives one) |
| `anrede` | `Sehr geehrte Frau <Name>,` if known, else `Sehr geehrte Damen und Herren,` |
| `absatz_1` … `absatz_6` | body; `absatz_1` starts **lowercase** (it continues the salutation) |
| `gruss` / `signatur` | leave as is |

Also fill `content.json → lebenslauf → ort_datum` as the complete CV date line,
e.g. `Musterstadt 13.12.2026`.

Leaving a paragraph as its original text is allowed — only change what the job
actually requires. Changing all six is not a goal.

### 6. Write the email

`content.json → email`: `betreff` and `text` (German, plain text, no markdown).
Five to eight lines: which role, one sentence of fit, attachments named,
earliest start date, sign-off. Do not paste the letter into the mail.
`fill` writes it to `email.md`.

If the application goes through a portal instead, write the portal's
free-text field ("Anschreiben / Motivationsschreiben") the same way and note
the channel in `meta.kanal`.

### 7. Render and verify

```bash
$B fill "$FOLDER" --check   # validate, write nothing
$B fill "$FOLDER"           # content.json → .docx + email.md
$B pdf  "$FOLDER"           # .docx → .pdf, prints page counts
```

Then actually look at the result:

```bash
qlmanage -t -s 1400 -o "$TMPDIR" "$FOLDER/Anschreiben.pdf"
```

Read the PNG. Confirm: one page, no orphaned line, signature not colliding with
new text, no doubled spaces, recipient block correct. Fix `content.json` and
re-run. `fill` always renders from the pristine template, so repeated runs are
safe — but a document you edited by hand is protected and needs `--force`.

If a master template changed intentionally, re-baseline once:

```bash
$B fill "$FOLDER" --accept-layout
```

To see which slot drifted: `$B layout "$FOLDER"`. To find locators in a custom
template: `$B inspect <template.docx> --runs`.

### 8. Hand over

Print:

- folder path and the two PDF file names;
- the salary range with its source;
- `email.md` content, ready to paste;
- the follow-up date (10 days after sending);
- what still needs the user: save the job ad as `job.pdf`, upload or send,
  then `$B status "$FOLDER" --gesendet email`.

If the user sent it: `$B status "$FOLDER" --gesendet email|portal|post`.
Overview and overdue follow-ups: `$B list`.

## Quality gates — check every one

- [ ] `$B fill "$FOLDER" --check` passes (all slots match the template).
- [ ] `pdf` reports 1 page for the Anschreiben, 2 for the Lebenslauf.
- [ ] Rendered PNG inspected.
- [ ] Every factual claim traceable to the CV or a cited source.
- [ ] `absatz_1` starts lowercase; no paragraph starts with "Hiermit bewerbe ich mich".
- [ ] No "Ich" at the start of more than two sentences.
- [ ] German orthography: ß, Umlaute, "Damen und Herren" not "Damen und Herrn".
- [ ] No salary figure inside the letter unless the ad explicitly demands one.
- [ ] Email names the exact PDF files that exist in the folder.

## Troubleshooting

**`Vorlage weicht vom gespeicherten Layout ab`** — the user changed
`00_Base/*.docx` after the folder was created. Run `$B layout "$FOLDER"` to see
the exact slot. If the change was intended, `$B fill "$FOLDER"
--accept-layout`; otherwise restore the template. Never edit `layout.json` by
hand.

**`… wurde nach der letzten Erzeugung von Hand bearbeitet`** — a generated DOCX
(or `email.md`) has manual edits. Either move the change into the template, or
discard it with `$B fill "$FOLDER" --force`.

**`Zeile N existiert nicht`** — the recipient block or signature area has fewer
non-blank lines than the stored layout expects. Inspect the template with
`$B inspect … --runs` and fix the template or `00_Base/slots.json`.

**Absatz kann nicht sicher bearbeitet werden** — the target text sits in a
hyperlink or content control. Convert it to plain text in the template. The
document is left unchanged.

**PDF conversion fails** — `pdf` uses LibreOffice if present, else Microsoft
Word via AppleScript. Both need the document not to be open in Word with
unsaved changes. `brew install --cask libreoffice` gives a silent headless
path. macOS may ask for automation permission for Word.

**Wrong paragraph got the text** — the slot map is position-based (`body:7`,
`tbl:1:r19:c3:p2`). Re-inspect the base file and correct `00_Base/slots.json`.

**Letter spills to page 2** — cut words, not paragraphs. Target 3,000–3,900
characters over the six paragraphs; the warning in `fill` fires outside ±40 %
of the original length.
