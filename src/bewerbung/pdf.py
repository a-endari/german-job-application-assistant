"""DOCX -> PDF conversion, isolated behind a small backend interface.

Only two backends exist for now (LibreOffice, Microsoft Word). Everything that
is macOS-specific is confined to :class:`MacWordConverter` and
:func:`page_count`, so adding a Windows backend later does not touch the rest
of the tool.

A conversion is only reported as successful if the PDF exists, is non-trivial
in size, and was written by this run. A crashed converter must never leave the
impression that a usable PDF was produced.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .errors import PdfError

MIN_PDF_BYTES = 3_000
CONVERSION_TIMEOUT = 180

LIBREOFFICE_CANDIDATES = (
    "soffice",
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
)
WORD_CANDIDATES = ("/Applications/Microsoft Word.app",)


@dataclass(frozen=True)
class ConversionResult:
    source: Path
    target: Path
    backend: str
    pages: int | None
    size: int
    skipped: bool = False


class Converter(Protocol):
    name: str

    def available(self) -> bool: ...

    def convert(self, source: Path, target: Path) -> None: ...


class LibreOfficeConverter:
    name = "libreoffice"

    def __init__(self, executable: str | None = None):
        self.executable = executable or self._find()

    @staticmethod
    def _find() -> str | None:
        for candidate in LIBREOFFICE_CANDIDATES:
            if Path(candidate).is_file():
                return candidate
            found = shutil.which(candidate)
            if found:
                return found
        return None

    def available(self) -> bool:
        return bool(self.executable and Path(str(self.executable)).exists())

    def convert(self, source: Path, target: Path) -> None:
        if not self.executable:
            raise PdfError("LibreOffice ist nicht installiert")
        with tempfile.TemporaryDirectory(prefix="bewerbung-lo-") as profile:
            command = [
                self.executable,
                f"-env:UserInstallation={Path(profile).as_uri()}",
                "--headless",
                "--norestore",
                "--convert-to",
                "pdf",
                "--outdir",
                str(target.parent),
                str(source),
            ]
            _run(command, "LibreOffice")


class MacWordConverter:
    """Uses Microsoft Word via AppleScript.

    Paths are passed as ``argv`` and never interpolated into the script, so
    spaces, quotes and umlauts in folder names cannot break or inject code.
    """

    name = "microsoft-word"

    SCRIPT = """
on run argv
    set inFile to POSIX file (item 1 of argv)
    set outFile to item 2 of argv
    tell application "Microsoft Word"
        activate
        set theDoc to open file name inFile
        save as theDoc file name outFile file format format PDF
        close theDoc saving no
    end tell
end run
"""

    def __init__(self, app_paths: tuple[str, ...] = WORD_CANDIDATES):
        self.app_paths = app_paths

    def available(self) -> bool:
        if sys.platform != "darwin":
            return False
        return any(Path(path).exists() for path in self.app_paths) and bool(
            shutil.which("osascript")
        )

    def convert(self, source: Path, target: Path) -> None:
        _run(
            ["osascript", "-e", self.SCRIPT, str(source), str(target)],
            "Microsoft Word",
        )


def _run(command: list[str], label: str) -> None:
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=CONVERSION_TIMEOUT,
            check=False,
        )
    except FileNotFoundError as exc:
        raise PdfError(f"{label} wurde nicht gefunden: {exc}") from None
    except subprocess.TimeoutExpired:
        raise PdfError(f"{label} hat nach {CONVERSION_TIMEOUT}s nicht geantwortet") from None

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise PdfError(f"{label} ist fehlgeschlagen (Exit {completed.returncode}): {detail}")


def available_converters() -> list[Converter]:
    """Installed backends, best first."""
    candidates: list[Converter] = [LibreOfficeConverter(), MacWordConverter()]
    return [converter for converter in candidates if converter.available()]


def is_fresh(target: Path, source: Path) -> bool:
    if not target.exists():
        return False
    if target.stat().st_size < MIN_PDF_BYTES:
        return False
    return target.stat().st_mtime >= source.stat().st_mtime


def page_count(path: Path) -> int | None:
    """Page count via Spotlight metadata, then a raw PDF object scan.

    Spotlight is authoritative but unavailable in directories it does not
    index (temp folders, external volumes), so the byte scan is the fallback.
    Returns ``None`` rather than guessing.
    """
    path = Path(path)
    if sys.platform == "darwin" and shutil.which("mdls"):
        try:
            completed = subprocess.run(
                ["mdls", "-raw", "-name", "kMDItemNumberOfPages", str(path)],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
        except (subprocess.SubprocessError, OSError):
            completed = None
        if completed is not None:
            value = completed.stdout.strip()
            if value.isdigit():
                return int(value)
    return _page_count_from_bytes(path)


_PAGE_OBJECT = re.compile(rb"/Type\s*/Page(?![a-zA-Z])")


def _page_count_from_bytes(path: Path) -> int | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    found = len(_PAGE_OBJECT.findall(data))
    return found or None


def convert_document(source: Path, target: Path, *, force: bool = False) -> ConversionResult:
    source = Path(source)
    target = Path(target)
    if not source.exists():
        raise PdfError(f"DOCX fehlt: {source}")

    if not force and is_fresh(target, source):
        return ConversionResult(
            source=source,
            target=target,
            backend="skip",
            pages=page_count(target),
            size=target.stat().st_size,
            skipped=True,
        )

    converters = available_converters()
    if not converters:
        raise PdfError(
            "Kein PDF-Konverter gefunden.\n"
            "  LibreOffice installieren:  brew install --cask libreoffice\n"
            "  oder Microsoft Word installieren (wird per AppleScript genutzt)."
        )

    started = time.time()
    errors: list[str] = []
    for converter in converters:
        target.unlink(missing_ok=True)
        try:
            converter.convert(source, target)
        except PdfError as exc:
            errors.append(f"{converter.name}: {exc}")
            continue
        if target.exists() and target.stat().st_size >= MIN_PDF_BYTES:
            if target.stat().st_mtime < started - 2:
                errors.append(f"{converter.name}: PDF wurde nicht neu geschrieben")
                continue
            return ConversionResult(
                source=source,
                target=target,
                backend=converter.name,
                pages=page_count(target),
                size=target.stat().st_size,
            )
        errors.append(f"{converter.name}: keine brauchbare PDF erzeugt")

    target.unlink(missing_ok=True)
    raise PdfError("PDF-Konvertierung fehlgeschlagen:\n  " + "\n  ".join(errors))


__all__ = [
    "MIN_PDF_BYTES",
    "ConversionResult",
    "Converter",
    "LibreOfficeConverter",
    "MacWordConverter",
    "available_converters",
    "convert_document",
    "is_fresh",
    "page_count",
]
