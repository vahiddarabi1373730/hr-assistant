"""Bounded local document routes. All external commands use private temp dirs."""

import io
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock

from app.config import settings
from app.parsing.extract_text import ExtractedText, ExtractionError, extract_text, sniff_kind

_OCR_LANGUAGES = ("fas", "eng")
_PDF_RENDER_SCALE = 2
_PDF_RENDER_LOCK = Lock()  # PDFium can only run on one thread at a time.


@dataclass
class PreparedDocument:
    text: str = ""
    truncated: bool = False
    route: str = "extracted"
    images: list[bytes] = field(default_factory=list)
    raw_text: str | None = None


def run_command(
    arguments: list[str], *, input_data: bytes | None = None, timeout: float | None = None
) -> bytes:
    try:
        result = subprocess.run(
            arguments,
            capture_output=True,
            input=input_data,
            timeout=settings.document_command_timeout if timeout is None else timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ExtractionError("document_tool_unavailable") from exc
    if result.returncode:
        raise ExtractionError("document_conversion_failed")
    return result.stdout


def scan_attachment(data: bytes) -> None:
    """Fail closed: unavailable scanner never permits an inbound attachment."""
    with tempfile.TemporaryDirectory(prefix="hr-scan-") as temporary:
        source = Path(temporary) / "attachment"
        source.write_bytes(data)
        try:
            result = subprocess.run(
                [settings.clamav_command, "--no-summary", str(source)],
                capture_output=True,
                timeout=settings.document_command_timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ExtractionError("scanner_unavailable") from exc
        if result.returncode == 1:
            raise ExtractionError("malware_detected")
        if result.returncode != 0:
            raise ExtractionError("scanner_unavailable")


def render_images(data: bytes, *, pdf: bool) -> list[bytes]:
    from PIL import Image

    result: list[bytes] = []
    try:
        if pdf:
            import pypdfium2 as pdfium

            with _PDF_RENDER_LOCK, pdfium.PdfDocument(data) as document:
                if len(document) > settings.resume_max_pages:
                    raise ExtractionError("too_many_pages")
                for index in range(len(document)):
                    page = document[index]
                    try:
                        if page.get_width() * page.get_height() * _PDF_RENDER_SCALE**2 > 20_000_000:
                            raise ExtractionError("document_too_large")
                        bitmap = page.render(scale=_PDF_RENDER_SCALE)
                        try:
                            output = io.BytesIO()
                            bitmap.to_pil().save(output, format="PNG")
                            result.append(output.getvalue())
                        finally:
                            bitmap.close()
                    finally:
                        page.close()
        else:
            with Image.open(io.BytesIO(data)) as image:
                if image.width * image.height > 20_000_000:
                    raise ExtractionError("document_too_large")
                if getattr(image, "n_frames", 1) > settings.resume_max_pages:
                    raise ExtractionError("too_many_pages")
                for index in range(getattr(image, "n_frames", 1)):
                    image.seek(index)
                    frame = image.convert("RGB")
                    frame.thumbnail((2400, 2400))
                    output = io.BytesIO()
                    frame.save(output, format="PNG")
                    result.append(output.getvalue())
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError("image_unreadable") from exc
    if not result or sum(map(len, result)) > settings.resume_max_bytes * 2:
        raise ExtractionError("document_too_large")
    return result


def _find_tesseract() -> str | None:
    if command := shutil.which("tesseract"):
        return command
    if os.name == "nt":
        for variable, directory in (("LOCALAPPDATA", "Programs"), ("ProgramFiles", "")):
            if root := os.environ.get(variable):
                executable = Path(root) / directory / "Tesseract-OCR/tesseract.exe"
                if executable.is_file():
                    return str(executable)
    return None


def extract_text_with_ocr(data: bytes, filename: str) -> ExtractedText:
    """Read a text document or recognize a scanned PDF locally."""
    try:
        return extract_text(data, filename)
    except ExtractionError as exc:
        if exc.reason != "scanned_or_empty":
            raise

    command = _find_tesseract() if settings.ocr_enabled else None
    if not command:
        raise ExtractionError("ocr_unavailable")
    try:
        languages = run_command([command, "--list-langs"]).decode("utf-8", "replace").splitlines()
    except ExtractionError as exc:
        raise ExtractionError("ocr_unavailable") from exc
    if not set(_OCR_LANGUAGES).issubset(languages):
        raise ExtractionError("ocr_unavailable")

    deadline = time.monotonic() + settings.document_command_timeout
    pages = []
    for image in render_images(data, pdf=True):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ExtractionError("ocr_failed")
        try:
            recognized = run_command(
                [
                    command,
                    "stdin",
                    "stdout",
                    "-l",
                    "+".join(_OCR_LANGUAGES),
                    "--dpi",
                    str(72 * _PDF_RENDER_SCALE),
                ],
                input_data=image,
                timeout=remaining,
            )
        except ExtractionError as exc:
            raise ExtractionError("ocr_failed") from exc
        pages.append(recognized.decode("utf-8", errors="replace"))
    return extract_text("\n".join(pages).encode(), "resume.txt")


def prepare_document(data: bytes, filename: str) -> PreparedDocument:
    kind = sniff_kind(data, filename)
    if kind in {"doc", "rtf"}:
        if not settings.legacy_conversion_enabled:
            raise ExtractionError("legacy_reupload")
        with tempfile.TemporaryDirectory(prefix="hr-office-") as temporary:
            root = Path(temporary)
            source = root / f"resume.{kind}"
            source.write_bytes(data)
            try:
                run_command(
                    [
                        settings.libreoffice_command,
                        f"-env:UserInstallation={(root / 'profile').as_uri()}",
                        "--headless",
                        "--convert-to",
                        "pdf",
                        "--outdir",
                        str(root),
                        str(source),
                    ]
                )
                data = (root / "resume.pdf").read_bytes()
            except (ExtractionError, OSError) as exc:
                raise ExtractionError("legacy_reupload") from exc
            return prepare_document(data, "resume.pdf")
    if kind == "image":
        if not settings.vision_enabled:
            raise ExtractionError("vision_unavailable")
        return PreparedDocument(route="vision_used", images=render_images(data, pdf=False))
    try:
        extracted = extract_text(data, filename)
        return PreparedDocument(extracted.text, extracted.truncated, raw_text=extracted.raw_text)
    except ExtractionError as exc:
        if kind != "pdf" or exc.reason != "scanned_or_empty":
            raise
    if settings.ocr_enabled:
        with tempfile.TemporaryDirectory(prefix="hr-ocr-") as temporary:
            source, output = Path(temporary) / "source.pdf", Path(temporary) / "ocr.pdf"
            source.write_bytes(data)
            try:
                run_command(
                    [
                        settings.ocr_command,
                        "--skip-text",
                        "--language",
                        "+".join(_OCR_LANGUAGES),
                        "--output-type",
                        "pdf",
                        str(source),
                        str(output),
                    ]
                )
                extracted = extract_text(output.read_bytes(), "ocr.pdf")
                return PreparedDocument(
                    extracted.text, extracted.truncated, "ocr_applied", raw_text=extracted.raw_text
                )
            except ExtractionError, OSError:
                pass  # unusable OCR falls through to bounded image extraction
    if settings.vision_enabled:
        return PreparedDocument(route="vision_used", images=render_images(data, pdf=True))
    raise ExtractionError("scanned_or_empty")
