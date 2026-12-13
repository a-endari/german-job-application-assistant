"""The German cover email as a Markdown draft.

Kept separate from document generation: the mail is text, the letter is DOCX,
and only ``fill`` decides whether the draft may be regenerated.
"""

from __future__ import annotations

from typing import Any

ATTACHMENTS = ("Anschreiben.pdf", "Lebenslauf.pdf")


def render_email(content: dict[str, Any]) -> str | None:
    """Render ``email.md``, or ``None`` when there is nothing to render."""
    email = content.get("email") or {}
    subject = str(email.get("betreff") or "").strip()
    body = str(email.get("text") or "").strip()
    if not subject and not body:
        return None

    meta = content.get("meta") or {}
    recipient = str(meta.get("empfaenger_email") or "").strip() or "—"

    lines = [
        "# E-Mail",
        "",
        f"**An:** {recipient}",
        f"**Betreff:** {subject or '—'}",
        f"**Anhänge:** {', '.join(ATTACHMENTS)}",
        "",
        "---",
        "",
        body,
        "",
    ]
    return "\n".join(lines)


__all__ = ["ATTACHMENTS", "render_email"]
