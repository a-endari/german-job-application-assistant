# Troubleshooting

## `profile.json fehlt`

```bash
mkdir -p ~/Documents/Bewerbungen/00_Base
cp examples/profile.example.json ~/Documents/Bewerbungen/00_Base/profile.json
```

Then edit the file. `bewerbung` never guesses your identity.

## `Vorlage für anschreiben nicht gefunden`

The file name in `profile.json` does not match the file in `00_Base/`.
Either rename the file or fix `anschreiben_datei` / `lebenslauf_datei`.
Relative names are resolved against `00_Base/`; absolute paths are used as-is.

## `Vorlage weicht vom gespeicherten Layout ab`

You changed a master template after the application folder was created.
`layout.json` still remembers the old text, so the tool refuses to write into a
position that may now contain something else.

- If the change was accidental: restore the template.
- If the change was intended: run
  `bewerbung fill "<folder>" --accept-layout` once.
- To see all differences first: `bewerbung layout "<folder>"`.

## `… wurde nach der letzten Erzeugung von Hand bearbeitet`

You edited a generated `Anschreiben.docx` or `Lebenslauf.docx` in Word.
`fill` will not silently destroy that work.

- Keep the manual edit: move the change into the template in `00_Base/`, or
  leave the document as it is and skip `fill`.
- Discard it: `bewerbung fill "<folder>" --force` rebuilds both documents from
  the pristine template.

The same protection exists for `email.md`; `--force` regenerates it too.

## `Zeile N existiert nicht in body:X`

The slot map expects more non-blank lines than the paragraph has. Typical
causes:

- the recipient block in the template now has a different number of lines;
- a blank line was removed, shifting the numbering;
- the wrong template is configured.

Inspect the document:

```bash
bewerbung inspect ~/Documents/Bewerbungen/00_Base/Anschreiben_Muster.docx --runs
bewerbung layout "001"
```

Fix the template, or provide a matching `00_Base/slots.json` (see
[configuration.md](configuration.md)).

## `Dieses Werkzeug kann den Absatz nicht sicher bearbeiten`

The text to replace sits inside a hyperlink, a content control or another XML
structure that cannot be edited without risking the layout.

- Convert the hyperlink to plain text in the template, or
- move the field to a normal paragraph and update `slots.json`.

The document is left unchanged; nothing is half-written.

## PDF conversion fails

`pdf` tries LibreOffice first, then Microsoft Word.

1. Install LibreOffice for the most reliable path:

   ```bash
   brew install --cask libreoffice
   ```

2. With Word: allow automation in *System Settings → Privacy & Security →
   Automation*. Word may show a permission dialog on first use.
3. Close the document in Word if it is open with unsaved changes.
4. Try a single file:

   ```bash
   bewerbung pdf "001" --force
   ```

The command only reports success if a fresh, non-trivial PDF was produced.
If the converter returns without writing, the old PDF is deleted and an error
is printed rather than leaving a stale file that looks current.

## `Seitenzahl unbekannt`

Page counting uses Spotlight metadata and falls back to scanning the PDF
objects. Both can fail for unusual PDFs; the conversion itself is still
verified by existence, size and modification time. Open the PDF to check the
page count, or use `bewerbung pdf` again.

## Spaces or umlauts in paths

All paths are passed as separate process arguments, never interpolated into a
shell string or AppleScript source. Folder names with spaces, quotes and
umlauts are safe. Quote paths in your own shell commands:

```bash
bewerbung fill "2026/001 - Beispiel GmbH - Servicetechniker - 2026-12-13"
```

## Several folders match `"001"`

Numbers are unique within a year, not across years. If two years contain
`001 - …`, `fill` refuses with a list. Pass the full folder name or the path.

## The letter spills onto page 2

`fill` prints a warning when a body paragraph deviates strongly in length from
the template. Cut words, not paragraphs. Keep the six-paragraph structure.
Check the rendered PDF, not only the DOCX.

## `layout.json` is out of date but the template did not change

Do not edit `layout.json` by hand. Delete it and run `fill` again; the tool
creates it from the current templates. If you want to keep a record first,
copy the folder.

## Word shows a repair prompt

That should not happen: every document is re-opened and structurally verified
before it replaces the target, and the master template is never modified.
If it does, the generated file is suspect. Rebuild with
`bewerbung fill "<folder>" --force`. If the prompt persists, the source
template is likely damaged; open it in Word, save it, and re-baseline with
`--accept-layout`.

## Tests fail on another machine

The suite is offline and never touches `~/Documents/Bewerbungen`. It uses the
committed fictional templates and fake PDF converters. If `pytest` is not
installed:

```bash
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m pytest
```
