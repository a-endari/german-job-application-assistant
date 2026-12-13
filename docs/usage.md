# Usage

All commands read and write a data directory. The default is
`~/Documents/Bewerbungen`; override it globally with `--home PATH` or the
`BEWERBUNG_HOME` environment variable.

```bash
bewerbung [--home PATH] <command> [options]
```

Exit codes: `0` success, `1` expected error (printed in German on stderr),
`2` invalid command line.

## `new` — create an application folder

```bash
bewerbung new --firma "SAP SE" --titel "Servicetechniker (m/w/d)" \
              [--kennziffer "12345"] [--datum 2026-12-13] \
              [--quelle StepStone] [--url "https://…"]
```

Creates `<home>/<year>/<NNN> - <Firma> - <Titel> - <YYYY-MM-DD>/` with:

- `meta.json` — number, company, title, reference number, date, source, URL;
- `content.json` — pre-filled with the current template text, dates updated;
- `layout.json` — baseline of where every field sits in the templates;
- `job.md` — skeleton for the ad and the key facts;
- `Anschreiben.docx` and `Lebenslauf.docx` — pristine copies of the templates.

It does **not** create `email.md`; that only appears once `content.json`
contains an email.

The date defaults to today. `--datum` accepts `YYYY-MM-DD`.

## `fill` — apply `content.json` to the Word documents

```bash
bewerbung fill "001" [--check] [--force] [--accept-layout]
```

The folder may be given as:

- the full folder name (`"001 - SAP SE - Servicetechniker - 2026-12-13"`),
- the number (`"001"` or `"1"`),
- a case-insensitive fragment of the folder name,
- an absolute or relative path to the folder.

What happens, in order:

1. `content.json` is validated against the slot map.
2. Every slot is checked against the template baseline in `layout.json`.
3. Both documents are edited in memory.
4. Each document is written to a temporary file, re-opened and verified.
5. Only then are the final files replaced atomically.

If anything fails, **nothing is written**. A failed run never leaves a
half-edited document behind.

Options:

| Option | Effect |
|---|---|
| `--check` | validate only; never writes |
| `--force` | overwrite documents that were edited by hand (they are rebuilt from the template) |
| `--accept-layout` | re-baseline `layout.json` from the current templates |

`fill` also writes `email.md` from `content.json → email`, unless a human
edited that file since the last generation. `--force` regenerates it as well.

Manual-edit protection: hashes of generated files are stored in
`.fill-state.json`. A document counts as safe to overwrite when it is
byte-identical to the template or still matches the recorded hash. Otherwise
`fill` stops with a message and changes nothing.

## `pdf` — export both documents

```bash
bewerbung pdf "001" [--force]
```

Skips a PDF when it is newer than its DOCX and plausibly sized. `--force`
converts again. A conversion counts as successful only if the PDF exists, is
non-trivial in size and was written by this run. Page counts are printed when
they can be determined; an Anschreiben longer than one page triggers a warning.

## `text` — print the plain text of a template

```bash
bewerbung text anschreiben
bewerbung text lebenslauf
```

Useful to read the user's base documents without Word, and the source of truth
for claims that may appear in the letter.

## `profile` — check data directory, profile and templates

```bash
bewerbung profile
bewerbung profile --json
```

Read-only. Prints the resolved data directory, whether `profile.json` and
`profile.md` were loaded, the front matter keys of the Markdown profile, JSON
keys that the generator does not use (they are preserved, not an error), and
both master templates with their file sizes. Exits `1` only when a required
file cannot be loaded; a missing optional `profile.md` is reported as
`fehlt (optional)`.

## `inspect` — show paragraphs and locators

```bash
bewerbung inspect path/to/file.docx [--runs]
```

Prints every body paragraph as `body:N: '…'` and every non-empty table cell
paragraph as `tbl:T:rR:cC:pP: '…'`. `--runs` additionally shows the formatting
flags of every run. This is the tool to use when a custom template needs a
new slot map.

## `layout` — check a folder against its templates

```bash
bewerbung layout "001"
```

Prints every slot with its locator and `OK` / `ABWEICHUNG`. Run it after
editing a master template to see exactly which slot drifted.

## `status` — record sending and follow-ups

```bash
bewerbung status "001" --gesendet email|portal|post|sonstiges
bewerbung status "001" --notiz "Telefonat am 15.12."
bewerbung status "001" --followup-erledigt
```

Status is stored in `status.json`. Sending again clears a previous
`followup_erledigt`, starting a new follow-up cycle (10 days).

## `list` — overview and due follow-ups

```bash
bewerbung list
bewerbung list --json
```

Shows every application with sent date, channel and a follow-up warning.
Completed follow-ups are reported as done and never stay "overdue". `--json`
is intended for scripts and assistants.

## Global options

```bash
bewerbung --version
bewerbung --help
bewerbung <command> --help
```
