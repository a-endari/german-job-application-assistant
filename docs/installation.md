# Installation

## Requirements

| Component | Requirement |
|---|---|
| Operating system | macOS (tested). Linux/Windows are not supported yet. |
| Python | 3.10 or newer |
| Python packages | `python-docx` (installed automatically) |
| PDF export | LibreOffice **or** Microsoft Word |
| AI assistant | optional; any tool that can read and write JSON |

The DOCX/JSON core is platform-neutral, but path handling and PDF export are
currently macOS-specific.

## Install with uv (recommended)

```bash
git clone <your-repo-url> german-job-application-assistant
cd german-job-application-assistant

uv venv .venv
uv pip install --python .venv/bin/python -e .
source .venv/bin/activate

bewerbung --version
```

`uv` is not required; a plain virtual environment works as well:

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/bewerbung --version
```

For development (tests, linter):

```bash
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m pytest
.venv/bin/ruff check .
```

## PDF backends

`bewerbung pdf` uses the first available backend:

1. **LibreOffice** — silent and headless, the most predictable option:

   ```bash
   brew install --cask libreoffice
   ```

2. **Microsoft Word** — used through AppleScript if LibreOffice is absent.
   Word must be installed and macOS must allow automation:

   - open *System Settings → Privacy & Security → Automation*;
   - allow your terminal (or the app running the CLI) to control
     *Microsoft Word*.

   The first conversion may show a permission prompt. Accept it once.

Both backends close the opened document without saving. Do not edit the same
document in Word while a conversion is running.

## First run

Create the data directory and copy the fictional example templates:

```bash
mkdir -p ~/Documents/Bewerbungen/00_Base
cp examples/profile.example.json ~/Documents/Bewerbungen/00_Base/profile.json
cp examples/templates/Anschreiben_Muster.docx ~/Documents/Bewerbungen/00_Base/
cp examples/templates/Lebenslauf_Basis.docx ~/Documents/Bewerbungen/00_Base/
```

Edit `profile.json` (name, city, email, phone) and replace the two `.docx`
files with your own templates. A detailed `00_Base/profile.md` is optional but
recommended: it gives the assistant career context without changing the
machine-readable JSON. See [configuration.md](configuration.md) for the slot
map that tells the tool where each field lives.

Then check the installation without generating anything:

```bash
bewerbung profile
```

```bash
bewerbung text anschreiben
bewerbung new --firma "Beispiel GmbH" --titel "Servicetechniker (m/w/d)"
bewerbung fill "001"
bewerbung pdf "001"
```

Using a different data directory:

```bash
bewerbung --home ~/Applications/Bewerbungen list
# or
export BEWERBUNG_HOME=~/Applications/Bewerbungen
```

Precedence: `--home` > `BEWERBUNG_HOME` > `~/Documents/Bewerbungen`.

## Uninstall

```bash
uv pip uninstall german-job-application-assistant
```

Your application data lives outside the repository and is never removed.
