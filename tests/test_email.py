"""email.py: the Markdown cover-mail draft."""

from __future__ import annotations

from bewerbung.email import ATTACHMENTS, render_email


def test_render_email_full(content_example):
    rendered = render_email(content_example)
    assert rendered is not None
    assert "# E-Mail" in rendered
    assert "**An:** bewerbung@example.com" in rendered
    assert "**Betreff:** Bewerbung als Servicetechniker" in rendered
    assert "Anschreiben.pdf" in rendered
    assert "Mit freundlichen Grüßen" in rendered
    assert ATTACHMENTS == ("Anschreiben.pdf", "Lebenslauf.pdf")


def test_render_email_without_recipient_uses_dash():
    content = {"email": {"betreff": "Hi", "text": "Text"}}
    rendered = render_email(content)
    assert rendered is not None
    assert "**An:** —" in rendered


def test_render_email_nothing_to_render():
    assert render_email({}) is None
    assert render_email({"email": {"betreff": "", "text": "  "}}) is None


def test_render_email_only_subject():
    rendered = render_email({"email": {"betreff": "Nur Betreff", "text": ""}})
    assert rendered is not None
    assert "Nur Betreff" in rendered
