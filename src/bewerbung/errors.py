"""Exception hierarchy.

Every user-facing failure raises a :class:`BewerbungError` subclass. The CLI
catches it, prints a readable German message and exits with status 1. Nothing
below the CLI layer calls ``sys.exit`` and nothing prints to stdout, so the
library stays testable.
"""

from __future__ import annotations


class BewerbungError(Exception):
    """Base class for all expected errors."""


class ConfigError(BewerbungError):
    """profile.json is missing, unreadable or incomplete."""


class ApplicationError(BewerbungError):
    """Application folder/numbering/lookup problem."""


class ApplicationNotFound(ApplicationError):
    pass


class AmbiguousApplication(ApplicationError):
    pass


class ContentError(BewerbungError):
    """content.json is missing or does not match the expected schema."""


class TemplateStructureError(BewerbungError):
    """A slot locator or anchor no longer matches the Word template."""


class UnsupportedParagraph(BewerbungError):
    """The paragraph contains structures this tool cannot edit safely."""


class FillValidationError(BewerbungError):
    """One or more fields could not be applied; nothing was written."""

    def __init__(self, problems: list[FieldProblem]):
        self.problems = problems
        super().__init__("\n".join(p.format() for p in problems))


class FieldProblem:
    """A single, reportable problem tied to a document and a field."""

    __slots__ = ("document", "field", "message")

    def __init__(self, document: str, field: str, message: str):
        self.document = document
        self.field = field
        self.message = message

    def format(self) -> str:
        return f"{self.document}.{self.field}: {self.message}"

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"FieldProblem({self.format()!r})"


class ManualEditError(BewerbungError):
    """An output file was edited by hand and would be overwritten."""


class PdfError(BewerbungError):
    """PDF conversion failed or produced an unusable file."""
