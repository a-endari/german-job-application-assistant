"""pdf.py: backend isolation, verification, no false success.

No test here calls LibreOffice, Word or osascript. The subprocess boundary is
patched, so the suite runs on any machine without office software and without
network access.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from bewerbung import pdf
from bewerbung.errors import PdfError
from bewerbung.pdf import (
    MIN_PDF_BYTES,
    LibreOfficeConverter,
    MacWordConverter,
    convert_document,
    is_fresh,
    page_count,
)

PDF_HEADER = b"%PDF-1.4\n"
PAGE = b"<< /Type /Page /Parent 2 0 R >>\n"


def fake_pdf(pages: int = 1) -> bytes:
    body = PDF_HEADER + PAGE * pages
    return body + b"0" * max(0, MIN_PDF_BYTES - len(body))


class FakeConverter:
    name = "fake"

    def __init__(self, writer=None, error: Exception | None = None):
        self.writer = writer
        self.error = error
        self.calls = 0

    def available(self) -> bool:
        return True

    def convert(self, source: Path, target: Path) -> None:
        self.calls += 1
        if self.error is not None:
            raise self.error
        if self.writer is not None:
            self.writer(target)


def write_ok(target: Path) -> None:
    target.write_bytes(fake_pdf(1))


# --------------------------------------------------------------------------
# is_fresh
# --------------------------------------------------------------------------


def test_is_fresh_requires_file_size_and_newer_mtime(tmp_path):
    source = tmp_path / "a.docx"
    source.write_bytes(b"x")
    target = tmp_path / "a.pdf"

    assert is_fresh(target, source) is False

    target.write_bytes(b"x" * MIN_PDF_BYTES)
    old = time.time() - 3600
    os.utime(target, (old, old))
    assert is_fresh(target, source) is False

    future = time.time() + 60
    os.utime(target, (future, future))
    assert is_fresh(target, source) is True


def test_is_fresh_rejects_degenerate_pdf(tmp_path):
    source = tmp_path / "a.docx"
    source.write_bytes(b"x")
    target = tmp_path / "a.pdf"
    target.write_bytes(b"%PDF-1.4")
    future = time.time() + 60
    os.utime(target, (future, future))
    assert is_fresh(target, source) is False


# --------------------------------------------------------------------------
# convert_document
# --------------------------------------------------------------------------


def test_convert_document_skips_fresh_pdf(tmp_path, monkeypatch):
    source = tmp_path / "a.docx"
    source.write_bytes(b"x")
    target = tmp_path / "a.pdf"
    target.write_bytes(fake_pdf(1))
    future = time.time() + 60
    os.utime(target, (future, future))

    def boom():
        raise AssertionError("converter must not be called")

    monkeypatch.setattr(pdf, "available_converters", boom)

    result = convert_document(source, target)

    assert result.skipped is True
    assert result.backend == "skip"
    assert result.target == target


def test_convert_document_missing_source(tmp_path):
    with pytest.raises(PdfError, match="DOCX fehlt"):
        convert_document(tmp_path / "fehlt.docx", tmp_path / "fehlt.pdf")


def test_convert_document_without_backend(tmp_path, monkeypatch):
    source = tmp_path / "a.docx"
    source.write_bytes(b"x")
    monkeypatch.setattr(pdf, "available_converters", list)

    with pytest.raises(PdfError) as excinfo:
        convert_document(source, tmp_path / "a.pdf")

    message = str(excinfo.value)
    assert "Kein PDF-Konverter" in message
    assert "libreoffice" in message


def test_convert_document_success(tmp_path, monkeypatch):
    source = tmp_path / "a.docx"
    source.write_bytes(b"x")
    target = tmp_path / "a.pdf"
    converter = FakeConverter(writer=lambda path: path.write_bytes(fake_pdf(2)))
    monkeypatch.setattr(pdf, "available_converters", lambda: [converter])
    monkeypatch.setattr(pdf.sys, "platform", "linux")

    result = convert_document(source, target)

    assert result.backend == "fake"
    assert result.skipped is False
    assert result.size >= MIN_PDF_BYTES
    assert result.pages == 2
    assert target.exists()


def test_convert_document_falls_through_to_second_backend(tmp_path, monkeypatch):
    source = tmp_path / "a.docx"
    source.write_bytes(b"x")
    target = tmp_path / "a.pdf"
    broken = FakeConverter(error=PdfError("kaputt"))
    working = FakeConverter(writer=write_ok)
    monkeypatch.setattr(pdf, "available_converters", lambda: [broken, working])

    result = convert_document(source, target)

    assert result.backend == "fake"
    assert broken.calls == 1
    assert working.calls == 1


def test_convert_document_reports_all_errors(tmp_path, monkeypatch):
    source = tmp_path / "a.docx"
    source.write_bytes(b"x")
    target = tmp_path / "a.pdf"
    first = FakeConverter(error=PdfError("erster Fehler"))
    second = FakeConverter(error=PdfError("zweiter Fehler"))
    monkeypatch.setattr(pdf, "available_converters", lambda: [first, second])

    with pytest.raises(PdfError) as excinfo:
        convert_document(source, target)

    message = str(excinfo.value)
    assert "erster Fehler" in message
    assert "zweiter Fehler" in message
    assert not target.exists()


def test_convert_document_rejects_silent_no_op(tmp_path, monkeypatch):
    source = tmp_path / "a.docx"
    source.write_bytes(b"x")
    target = tmp_path / "a.pdf"
    noop = FakeConverter(writer=None)
    monkeypatch.setattr(pdf, "available_converters", lambda: [noop])

    with pytest.raises(PdfError, match="keine brauchbare PDF"):
        convert_document(source, target)

    assert not target.exists()


def test_convert_document_rejects_tiny_pdf(tmp_path, monkeypatch):
    source = tmp_path / "a.docx"
    source.write_bytes(b"x")
    target = tmp_path / "a.pdf"
    tiny = FakeConverter(writer=lambda path: path.write_bytes(b"%PDF-1.4"))
    monkeypatch.setattr(pdf, "available_converters", lambda: [tiny])

    with pytest.raises(PdfError, match="keine brauchbare PDF"):
        convert_document(source, target)


def test_convert_document_rejects_stale_file(tmp_path, monkeypatch):
    source = tmp_path / "a.docx"
    source.write_bytes(b"x")
    target = tmp_path / "a.pdf"

    def stale(path: Path) -> None:
        path.write_bytes(fake_pdf(1))
        old = time.time() - 3600
        os.utime(path, (old, old))

    converter = FakeConverter(writer=stale)
    monkeypatch.setattr(pdf, "available_converters", lambda: [converter])

    with pytest.raises(PdfError, match="nicht neu geschrieben"):
        convert_document(source, target)

    assert not target.exists()


def test_convert_document_force_skips_freshness(tmp_path, monkeypatch):
    source = tmp_path / "a.docx"
    source.write_bytes(b"x")
    target = tmp_path / "a.pdf"
    target.write_bytes(fake_pdf(1))
    converter = FakeConverter(writer=write_ok)
    monkeypatch.setattr(pdf, "available_converters", lambda: [converter])

    result = convert_document(source, target, force=True)

    assert converter.calls == 1
    assert result.skipped is False


# --------------------------------------------------------------------------
# page_count
# --------------------------------------------------------------------------


def test_page_count_from_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf.sys, "platform", "linux")
    path = tmp_path / "x.pdf"
    path.write_bytes(fake_pdf(3))
    assert page_count(path) == 3


def test_page_count_ignores_pages_node(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf.sys, "platform", "linux")
    path = tmp_path / "x.pdf"
    path.write_bytes(PDF_HEADER + b"<< /Type /Pages /Count 7 >>")
    assert page_count(path) is None


def test_page_count_unreadable_file(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf.sys, "platform", "linux")
    assert page_count(tmp_path / "fehlt.pdf") is None


# --------------------------------------------------------------------------
# Backends
# --------------------------------------------------------------------------


def test_macword_is_unavailable_off_darwin(monkeypatch):
    monkeypatch.setattr(pdf.sys, "platform", "linux")
    assert MacWordConverter().available() is False


def test_macword_passes_paths_as_argv(tmp_path, monkeypatch):
    calls: list[list[str]] = []
    monkeypatch.setattr(pdf, "_run", lambda command, label: calls.append(command))

    source = tmp_path / "Ordner mit Leerzeichen" / "Anschreiben.docx"
    target = tmp_path / "Ordner mit Leerzeichen" / "Anschreiben.pdf"
    MacWordConverter().convert(source, target)

    assert len(calls) == 1
    command = calls[0]
    assert command[:2] == ["osascript", "-e"]
    assert command[2] == MacWordConverter.SCRIPT
    assert command[3] == str(source)
    assert command[4] == str(target)
    assert " " in command[3]


def test_libreoffice_uses_isolated_profile(tmp_path, monkeypatch):
    calls: list[list[str]] = []
    monkeypatch.setattr(pdf, "_run", lambda command, label: calls.append(command))

    converter = LibreOfficeConverter(executable="/usr/bin/true")
    source = tmp_path / "a.docx"
    target = tmp_path / "out" / "a.pdf"
    converter.convert(source, target)

    command = calls[0]
    assert command[0] == "/usr/bin/true"
    assert command[1].startswith("-env:UserInstallation=file://")
    assert "--headless" in command
    assert command[command.index("--outdir") + 1] == str(target.parent)
    assert command[-1] == str(source)


def test_libreoffice_missing_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(LibreOfficeConverter, "_find", staticmethod(lambda: None))
    converter = LibreOfficeConverter()
    assert converter.available() is False
    with pytest.raises(PdfError, match="nicht installiert"):
        converter.convert(tmp_path / "a.docx", tmp_path / "a.pdf")


def test_run_reports_missing_executable(monkeypatch):
    def boom(*args, **kwargs):
        raise FileNotFoundError("nope")

    monkeypatch.setattr(pdf.subprocess, "run", boom)
    with pytest.raises(PdfError, match="wurde nicht gefunden"):
        pdf._run(["nope"], "Test")


def test_run_reports_nonzero_exit(monkeypatch):
    class Completed:
        returncode = 2
        stdout = ""
        stderr = "Fehlermeldung"

    monkeypatch.setattr(pdf.subprocess, "run", lambda *a, **k: Completed())
    with pytest.raises(PdfError, match="Fehlermeldung"):
        pdf._run(["x"], "Test")
