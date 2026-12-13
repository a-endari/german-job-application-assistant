# German Job Application Assistant

A small, deterministic command line tool that turns one job ad into a complete
German application folder: tailored **Anschreiben**, **Lebenslauf**, PDFs, a
cover email draft and follow-up tracking.

It does **not** call an AI. It handles the part that must never be left to a
language model — reading and writing Word documents without destroying their
formatting — and exposes a plain JSON contract for the part a model is good at:
research, German prose and salary estimation. Any assistant (OpenCode, Claude,
ChatGPT, a script) can drive it.

```text
job ad ──► AI: research, letters, salary ──► content.json ──► bewerbung fill ──► DOCX ──► PDF
```

## Why

Applying in Germany means a tailored letter per job, in a fixed layout, with the
date changed in two documents. Doing that by hand is slow; doing it with an LLM
editing `.docx` files corrupts fonts, tables and signatures. This tool keeps the
model writing **text** and keeps Python writing **documents**.

## Features

- **Formatting-safe DOCX editing** — text is replaced run by run inside the
  original template. Fonts, bold text, spacing, tables, headers/footers, images
  and page layout are preserved; the master templates are never modified.
- **Two-phase generation** — everything is validated before anything is
  written, documents are rendered to temporary files, re-opened and verified,
  then replaced atomically. A failed run leaves the previous state intact.
- **Manual-edit protection** — a document you edited in Word is not silently
  overwritten.
- **Profile check** — `bewerbung profile` loads `profile.json` and the optional
  Markdown profile, verifies both master templates and writes nothing.
- **Template drift detection** — if the master template changes underneath a
  layout, `fill` stops with a clear error instead of writing into the wrong
  paragraph.
- **Yearly folders** with a running number, plus `meta.json`, `content.json`,
  `layout.json`, `status.json`.
- **PDF export** via LibreOffice (headless) or Microsoft Word (AppleScript),
  with real verification that the PDF exists and is usable.
- **Status and follow-up tracking** with explicit completion.

## Requirements

| | |
|---|---|
| OS | macOS (tested). Windows is a future goal, not supported yet. |
| Python | 3.10+ |
| Python deps | `python-docx` |
| PDF export | LibreOffice **or** Microsoft Word |
| AI | optional — any assistant that can read/write JSON |

## Installation

```bash
git clone <your-repo-url> german-job-application-assistant
cd german-job-application-assistant

uv venv .venv
uv pip install --python .venv/bin/python -e .
source .venv/bin/activate

bewerbung --version
```

Without `uv`: `python3 -m venv .venv && .venv/bin/pip install -e .`

Install LibreOffice for silent PDF export:

```bash
brew install --cask libreoffice
```

## Quick start

```bash
# 1. Create the data directory and copy the example templates
mkdir -p ~/Documents/Bewerbungen/00_Base
cp examples/profile.example.json ~/Documents/Bewerbungen/00_Base/profile.json
cp examples/templates/*.docx ~/Documents/Bewerbungen/00_Base/
#    The example file names already match profile.json.
#    Optional: put your detailed candidate context into 00_Base/profile.md.

# 2. Check the configuration (read-only, generates nothing)
bewerbung profile

# 3. Create an application
bewerbung new --firma "Beispiel Medizintechnik GmbH" \
              --titel "Servicetechniker Medizintechnik (m/w/d)" \
              --kennziffer "12345" --quelle StepStone

# 4. Fill job.md and content.json (by hand, or let your AI assistant do it)
# 5. Generate
bewerbung fill "001"
bewerbung pdf  "001"

# 6. After sending
bewerbung status "001" --gesendet email
bewerbung list
```

The generated folder:

```text
2026/001 - Beispiel Medizintechnik GmbH - Servicetechniker Medizintechnik - 2026-12-13/
├── job.md            job ad + key facts (you or the AI)
├── job.pdf           screenshot/print of the ad (optional, you)
├── notes.md          company research + salary notes (AI)
├── content.json      every text field (AI)
├── layout.json       where each field sits in the template (generated)
├── Anschreiben.docx / .pdf
├── Lebenslauf.docx / .pdf
├── email.md          subject + body of the cover email
└── status.json       sent date, channel, follow-up
```

## Documentation

| Document | Content |
|---|---|
| [docs/installation.md](docs/installation.md) | Requirements, setup, PDF backends |
| [docs/usage.md](docs/usage.md) | Every command and option |
| [docs/configuration.md](docs/configuration.md) | `profile.json`, templates, custom slot maps |
| [docs/workflow.md](docs/workflow.md) | The AI contract: inputs, outputs, JSON schema |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Profiles, templates, PDF, Word |

The `skills/bewerbung/` directory contains a ready-made
[OpenCode](https://opencode.ai) skill (prompt + German style guide) that drives
this CLI end to end. It is an adapter, not a dependency.

## Limitations

- **macOS only** for this release. Windows PDF export and path handling are
  planned; the DOCX/JSON core is already platform-neutral.
- **Positional layout map.** The default map targets the shipped example
  templates. A user with a different template writes `00_Base/slots.json`
  (see [docs/configuration.md](docs/configuration.md)).
- **No scraping.** Job boards block headless browsers; the ad text is pasted or
  saved manually.
- **No AI in the box.** Research, prose and salary estimates come from your
  assistant. The tool never invents or verifies content.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Please never commit real application
data — see [Security](#security).

## Security

This repository intentionally contains **no** personal data: no real name,
address, phone number, email, CV, cover letter, job ad or generated PDF. The
example profile and templates use fictional data (`Max Mustermann`). Your own
data lives outside the repository, in `~/Documents/Bewerbungen`, and `.gitignore`
also blocks it if you work inside the repo.

## License

MIT — see [LICENSE](LICENSE).
