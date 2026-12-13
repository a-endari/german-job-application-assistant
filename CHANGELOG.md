# Changelog

All notable changes to this project are documented here.

## 0.2.0 — 2026-12-13

A rewrite of the original single-file script into an installable package.
The workflow, folder layout and document output are unchanged.

### Added

- Installable package with a `bewerbung` console script
  (`python -m bewerbung` also works).
- Position-based slot map (`layout.json`) and template-drift detection.
  Placeholder anchors and personal strings were removed from the code.
- Optional Markdown candidate profile (`00_Base/profile.md`) loaded as
  assistant context; unreadable files raise instead of being ignored.
- `bewerbung profile` read-only check for data directory, profile files and
  master templates (`--json` for scripts).
- Custom template support through `00_Base/slots.json`.
- `bewerbung inspect` to find paragraph and table locators.
- `bewerbung layout` to check a folder against its templates.
- `--accept-layout` to re-baseline after an intentional template change.
- Manual-edit protection for DOCX and `email.md` via `.fill-state.json`.
- Atomic writes: validate everything, render to temp files, verify, then
  replace. A failed run writes nothing.
- pytest suite (offline, temporary directories only).
- Ruff and pytest configuration, GitHub Actions CI.
- Documentation, fictional example templates, MIT licence.
- `--json` output for `bewerbung list`.

### Fixed

- `fill` could leave one document updated and the other untouched when the
  second one failed.
- `--force` was parsed but ignored.
- `email.md` was silently overwritten, destroying manual edits.
- `list` checked for `"followup"` in the folder name, so completed follow-ups
  were still reported as overdue.
- Application lookup was ambiguous for numbers shared across years; it now
  raises a clear error listing the candidates.
- PDF conversion reported success even when no file was written. It now
  verifies existence, size and modification time, and deletes stale output.
- AppleScript conversion interpolated paths into a script string, breaking on
  quotes and allowing injection. Paths are now passed as arguments.
- A missing `mdls` result is handled instead of being treated as zero pages.
- Library code no longer calls `sys.exit` or prints to stdout.

### Changed

- `profile.json` and `content.json` are validated before any write.
- `profile.md` is read as UTF-8; a broken file is reported, never skipped
  silently.
- PDF backends are isolated behind a `Converter` interface.
- `ort` / `datum_lang` were replaced by the complete line `ort_datum_lang`
  (for example `"Musterstadt, den 13. Dezember 2026"`).
- `new` no longer writes a placeholder `email.md`.
