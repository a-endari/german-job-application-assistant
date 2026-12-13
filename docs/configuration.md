# Configuration

Everything configurable lives in the data directory, never in the repository.

```text
~/Documents/Bewerbungen/
├── 00_Base/
│   ├── profile.json               # your identity + template file names
│   ├── Anschreiben_Muster.docx    # master cover letter
│   ├── Lebenslauf_Basis.docx      # master CV
│   └── slots.json                 # optional: custom slot map
└── 2026/
    └── 001 - Firma - Titel - 2026-12-13/
        ├── content.json           # every text field
        ├── layout.json            # template baseline (generated)
        ├── .fill-state.json       # hashes of generated files (generated)
        └── …
```

## `profile.json`

```json
{
  "name": "Max Mustermann",
  "stadt": "Musterstadt",
  "email": "max.mustermann@example.com",
  "telefon": "+49 170 0000000",
  "anschreiben_datei": "Anschreiben_Muster.docx",
  "lebenslauf_datei": "Lebenslauf_Basis.docx"
}
```

| Key | Required | Meaning |
|---|---|---|
| `anschreiben_datei` | yes | file name of the cover-letter template, relative to `00_Base/` or absolute |
| `lebenslauf_datei` | yes | file name of the CV template |
| `name`, `stadt`, `email`, `telefon` | no | used for pre-filling and defaults |

Missing optional keys are treated as empty strings. Missing or empty template
names stop every command with a readable error.

## Template slot map

The tool does not use placeholder tokens inside the Word files. It addresses
positions: a body paragraph (`body:7`) or a table cell paragraph
(`tbl:1:r19:c3:p2`), and either the whole paragraph or one of its non-blank
lines.

The default map in `src/bewerbung/layout.py` matches the example templates
shipped in `examples/templates/`:

| Document | Field | Locator | Mode |
|---|---|---|---|
| Anschreiben | `empfaenger_firma` | `body:1` | line 0 |
| Anschreiben | `empfaenger_strasse` | `body:1` | line 1 |
| Anschreiben | `empfaenger_ort` | `body:1` | line 2 |
| Anschreiben | `ort_datum_lang` | `body:2` | line 0 |
| Anschreiben | `betreff` | `body:4` | paragraph |
| Anschreiben | `anrede` | `body:5` | line 0 |
| Anschreiben | `absatz_1` … `absatz_6` | `body:7` … `body:12` | paragraph |
| Anschreiben | `gruss` | `body:14` | line 0 |
| Anschreiben | `signatur` | `body:15` | line 0 |
| Lebenslauf | `ort_datum` | `tbl:1:r19:c3:p2` | paragraph |

Line numbers count only non-blank lines and ignore leading/trailing whitespace
and zero-width characters. The invisible edge characters (for example the
non-breaking space in front of a date) stay untouched, which is what keeps the
layout stable.

### Custom slots

If your template differs, write `00_Base/slots.json`:

```json
{
  "anschreiben": [
    {"key": "empfaenger_firma", "loc": "body:1", "mode": "line", "line": 0},
    {"key": "betreff", "loc": "body:4", "mode": "paragraph"}
  ],
  "lebenslauf": [
    {"key": "ort_datum", "loc": "tbl:2:r4:c1:p1", "mode": "paragraph"}
  ]
}
```

Rules:

- both sections must exist and be non-empty;
- every slot needs `key` and `loc`;
- `mode` is `paragraph` (default) or `line`;
- `line` is required for `line` mode and zero-based;
- the keys must match the fields the tool writes (`empfaenger_firma`,
  `ort_datum_lang`, `betreff`, `anrede`, `absatz_1`…`absatz_6`, `gruss`,
  `signatur`, `ort_datum`); unknown keys are reported by `fill`;
- keys must be unique per document.

Find the right locators with `bewerbung inspect <template.docx> --runs`.

### `layout.json`

Generated per application when the folder is created. It stores the exact
expected text of every slot at that moment. `fill` compares the current
template against this baseline and refuses to write when it changed:

```text
Vorlage weicht vom gespeicherten Layout ab.
    erwartet: 'Musterfirma Medizintechnik GmbH'
    gefunden: 'Musterfirma Medizintechnik GmbH (neu)'
```

After an intentional template change, run `bewerbung fill "<folder>"
--accept-layout` once. This re-baselines all slots and then fills as usual.

## `content.json`

The only file an assistant or a human edits. See
[workflow.md](workflow.md) for the full schema.

## Files generated per application

| File | Purpose |
|---|---|
| `Anschreiben.docx` / `Lebenslauf.docx` | rendered documents |
| `Anschreiben.pdf` / `Lebenslauf.pdf` | PDF export |
| `email.md` | cover email as Markdown |
| `layout.json` | per-application template baseline |
| `.fill-state.json` | SHA-256 hashes for manual-edit protection |

`layout.json` and `.fill-state.json` are bookkeeping. Do not edit them by hand.

## Why there is no `--profile` flag

The profile belongs to the data directory, not to a single invocation. One
data directory = one person. Use different directories with `--home` or
`BEWERBUNG_HOME` for different people.
