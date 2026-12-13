# Contributing

Thanks for taking a look. This project is intentionally small: a deterministic
Python core, a thin CLI, and a JSON contract for assistants.

## Setup

```bash
git clone <your-repo-url> german-job-application-assistant
cd german-job-application-assistant

uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
source .venv/bin/activate
```

## Checks before a pull request

```bash
python -m pytest
ruff check .
ruff format --check .
```

Both must pass. The test suite is offline and runs in temporary directories.

## Rules

1. **Never commit personal application data.** No real names, addresses,
   phone numbers, emails, CVs, cover letters, job ads, company research,
   generated PDFs or screenshots. The example profile uses `Max Mustermann`
   and `example.com`.
2. **Never let the tool modify a master template.** `00_Base/` is read-only
   from the code's point of view. Tests must copy templates into `tmp_path`.
3. **Preserve formatting above all else.** A change that rewrites runs,
   drops spacing, or rebuilds paragraphs from plain text is not acceptable.
   `tests/test_docx_ops.py` and `tests/test_documents.py` are the guard rails.
4. **No silent partial writes.** Validate first, render to a temporary file,
   verify, then replace atomically.
5. **No AI calls in the package.** Research, prose and salary estimation are
   outside the tool. The CLI must stay deterministic and offline.
6. **German for users, English for code.** CLI messages, warnings and errors
   are German. Code, docstrings, comments, tests and documentation are English.
7. **Keep dependencies minimal.** `python-docx` only. A new dependency needs a
   strong reason.

## Adding or changing a slot

1. Update the example template generator if the structure is part of the
   shipped example (`tools/make_example_templates.py`), then regenerate:

   ```bash
   uv run tools/make_example_templates.py
   ```

2. Update `DEFAULT_SLOTS` in `src/bewerbung/layout.py`.
3. Update `docs/configuration.md`, `docs/workflow.md` and the shipped skill.
4. Add a test that fails when the template and slot map disagree
   (`tests/test_layout.py`).
5. Test with a copy of a real template, never the real one:

   ```bash
   export BEWERBUNG_HOME="$(mktemp -d)"
   mkdir -p "$BEWERBUNG_HOME/00_Base"
   # copy templates and profile, then run the full workflow
   ```

## Adding a PDF backend

Implement the `Converter` protocol in `src/bewerbung/pdf.py`
(`name`, `available()`, `convert(source, target)`) and add it to
`available_converters()`. Platform-specific code must stay inside the backend.
A backend that cannot prove it produced a fresh, usable PDF must raise
`PdfError`; silent success is forbidden.

## Commit messages

Short imperative subject, body only when the reason is not obvious:

```text
Fix follow-up listing after completion

cmd_list checked for "followup" in the folder name and therefore never saw
status.json. It now uses Application.followup_due().
```

## Reporting bugs

Include:

- the command you ran (with paths, no personal data);
- the German error message;
- `bewerbung --version` and Python version;
- whether LibreOffice or Word is installed;
- the output of `bewerbung layout "<folder>"`, if the problem is about a
  template.
