"""
Step 4.2 — get the text of every page of a PDF.

How it works, page by page:
1. Ask pypdf for the page's text. Typed PDFs store their text, so this is fast and exact.
2. If the page has fewer than OCR_MIN_CHARS letters/digits, it is probably a scan (a picture of
   text). Then:
   a. pypdfium2 renders the page to a greyscale image at OCR_DPI,
   a2. a tilted scan is turned straight (deskew, up to ±OCR_MAX_SKEW_DEGREES). Step 4.7 found that a
      3° tilt made Tesseract read "Rs. 1,50,000" as "Rs. 4,50,000" with high confidence,
   b. a 3×3 median filter removes dust specks (step 4.1: OCR accuracy ~90% → ~99%),
   c. Tesseract reads the image (pytesseract runs the `tesseract` program) and says how sure it
      is of each word. If the page's average confidence is below OCR_RETRY_CONFIDENCE, the filter
      is applied a second time and the page read again; the more confident reading wins
      (step 4.7: a 100 DPI scan went from 31% to 2.4% word errors). Good pages are read once.
   We keep whichever text is longer, so a short typed page (e.g. a signature page) is not lost.

Limits, so one bad file cannot block the worker:
- MAX_PDF_PAGES: refuse very long PDFs before doing any work.
- OCR_PAGE_TIMEOUT_SECONDS: Tesseract is a separate program, so pytesseract can kill it.
- EXTRACT_TIMEOUT_SECONDS: a deadline for the whole document, checked between pages.
- OCR_MAX_PIXELS: an oversized page is rendered at a lower DPI instead of filling the memory.

This module only reads files. Saving the result in MySQL is the worker's job (step 4.5).
It returns raw text; cleaning (headers, hyphens, page numbers) is step 4.3.
"""

from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium
import pytesseract
from PIL import Image, ImageFilter
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class ExtractionError(Exception):
    """A problem with the document itself (or missing OCR). `message` is safe to show the user."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class PageText:
    page_number: int  # 1-based, like the "p. 4" the user sees
    text: str
    ocr_used: bool
    seconds: float
    ocr_confidence: float | None = None  # Tesseract's average word confidence, 0–100 (None: no OCR)

    @property
    def char_count(self) -> int:
        return len(self.text)


@dataclass
class ExtractionResult:
    pages: list[PageText] = field(default_factory=list)
    seconds: float = 0.0

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def ocr_page_count(self) -> int:
        return sum(p.ocr_used for p in self.pages)

    @property
    def is_scanned(self) -> bool:
        """True if OCR was needed on any page (the documents.is_scanned column)."""
        return self.ocr_page_count > 0


def meaningful_chars(text: str) -> int:
    """Letters and digits only: spaces, NUL characters and stray symbols don't count as real text."""
    return sum(ch.isalnum() for ch in text)


def needs_ocr(text: str, min_chars: int) -> bool:
    return meaningful_chars(text) < min_chars


def open_pdf(path: Path, max_pages: int) -> PdfReader:
    """Open with pypdf and check it is readable, unlocked and not too long."""
    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            # Some PDFs are "encrypted" with an empty user password (only printing is restricted).
            # Those open fine; anything else needs a password we don't have.
            if not reader.decrypt(""):
                raise ExtractionError("PDF_PASSWORD_PROTECTED", "This PDF is password-protected.")
        page_count = len(reader.pages)
    except ExtractionError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as exc:
        logger.info("Can't open PDF %s: %s", path.name, exc)
        raise ExtractionError("PDF_DAMAGED", "This PDF looks damaged and can't be opened.") from None
    if page_count == 0:
        raise ExtractionError("PDF_NO_PAGES", "This PDF has no pages.")
    if page_count > max_pages:
        raise ExtractionError("PDF_TOO_MANY_PAGES", f"This PDF has {page_count} pages; the limit is {max_pages}.")
    return reader


def native_text(reader: PdfReader, index: int) -> str:
    """The text pypdf finds on one page. A broken page gives '' instead of failing the document."""
    try:
        return reader.pages[index].extract_text() or ""
    except Exception as exc:  # pypdf raises many kinds of errors on odd PDFs; one bad page shouldn't fail all
        logger.warning("pypdf could not read page %d: %s", index + 1, exc)
        return ""


def render_page(pdf: pdfium.PdfDocument, index: int, dpi: int, max_pixels: int) -> Image.Image:
    """Page → greyscale image. Lowers the DPI if the page is so large the image would exceed max_pixels."""
    page = pdf[index]
    try:
        width_pt, height_pt = page.get_size()  # PDF points: 1/72 inch
        scale = dpi / 72
        # pdfium rounds the image size UP to whole pixels, so check the rounded size
        while math.ceil(width_pt * scale) * math.ceil(height_pt * scale) > max_pixels:
            scale *= min(0.99, (max_pixels / (width_pt * scale * height_pt * scale)) ** 0.5)
        bitmap = page.render(scale=scale, grayscale=True)
        try:
            return bitmap.to_pil().convert("L")
        finally:
            bitmap.close()
    finally:
        page.close()


def skew_angle(image: Image.Image, limit: float = 5.0, step: float = 0.25) -> float:
    """
    How many degrees to rotate the page so its text lines are level (projection profile).

    Turn a small copy of the page through -limit…+limit degrees; for each angle, add up the ink in
    every pixel row. When the lines are level, rows alternate between "full of ink" (a text line)
    and "empty" (the gap between lines), so the row sums vary the most. That angle wins.
    """
    small = image.copy()
    small.thumbnail((800, 800))  # ~0.2 s for all angles; plenty of rows to see the lines
    ink = small.point(lambda p: 255 if p < 160 else 0)  # ink = white, so the corners rotation fills in (black) add nothing
    best_angle, best_score = 0.0, -1.0
    for i in range(round(2 * limit / step) + 1):
        angle = -limit + i * step
        rows = ink.rotate(angle, resample=Image.Resampling.NEAREST).resize((1, ink.height), Image.Resampling.BOX).tobytes()
        mean = sum(rows) / len(rows)
        score = sum((r - mean) ** 2 for r in rows)
        if score > best_score:
            best_angle, best_score = angle, score
    return best_angle


def deskew(image: Image.Image, limit: float) -> Image.Image:
    angle = skew_angle(image, limit) if limit > 0 else 0.0
    if abs(angle) < 0.3:  # straight enough; rotating would only blur it
        return image
    logger.info("Deskewing a scanned page by %.2f°", angle)
    return image.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=255)


def _tesseract(image: Image.Image, lang: str, timeout: int) -> tuple[str, float]:
    """One Tesseract run → (text, average word confidence). Text is rebuilt from the word boxes:
    words of a line joined by spaces, lines by a line break, paragraphs by a blank line."""
    try:
        data = pytesseract.image_to_data(image, lang=lang, timeout=timeout, output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractNotFoundError:
        raise ExtractionError(
            "OCR_UNAVAILABLE", "This PDF contains scanned pages, but OCR (Tesseract) is not installed on the server."
        ) from None
    except RuntimeError as exc:  # pytesseract raises RuntimeError("Tesseract process timeout")
        if "timeout" in str(exc).lower():
            raise ExtractionError("OCR_TIMEOUT", f"Reading a scanned page took longer than {timeout} s.") from None
        raise
    except pytesseract.TesseractError as exc:  # e.g. language data missing
        logger.error("Tesseract failed: %s", exc)
        raise ExtractionError("OCR_FAILED", "OCR could not read a scanned page.") from None
    lines: dict[tuple[int, int, int], list[str]] = {}
    confidences: list[float] = []
    for word, conf, block, par, line in zip(data["text"], data["conf"], data["block_num"], data["par_num"], data["line_num"],
                                            strict=True):
        if word.strip():
            lines.setdefault((block, par, line), []).append(word)
            if float(conf) >= 0:
                confidences.append(float(conf))
    out, previous = [], None
    for key in sorted(lines):
        if previous is not None and key[:2] != previous[:2]:
            out.append("")  # a new paragraph
        out.append(" ".join(lines[key]))
        previous = key
    return "\n".join(out), (sum(confidences) / len(confidences) if confidences else 0.0)


def ocr_image(image: Image.Image, lang: str, timeout: int, retry_below: float = 85.0) -> tuple[str, float]:
    """→ (text, confidence). Despeckle and read; a low-confidence page gets a second, stronger clean-up."""
    cleaned = image.filter(ImageFilter.MedianFilter(3))  # removes single-dot specks, keeps letters
    text, confidence = _tesseract(cleaned, lang, timeout)
    if text and confidence < retry_below:
        stronger = cleaned.filter(ImageFilter.MedianFilter(3))  # twice: rebuilds strokes of low-resolution scans
        text2, confidence2 = _tesseract(stronger, lang, timeout)
        logger.info("Low OCR confidence %.0f; second try gave %.0f", confidence, confidence2)
        if confidence2 > confidence:
            return text2, confidence2
    return text, confidence


def extract_pdf(path: Path, settings: Settings | None = None) -> ExtractionResult:
    """Text of every page, in order. Raises ExtractionError for problems with the file."""
    s = settings or get_settings()
    started = time.monotonic()
    deadline = started + s.extract_timeout_seconds
    reader = open_pdf(path, s.max_pdf_pages)
    result = ExtractionResult()
    pdf: pdfium.PdfDocument | None = None  # opened only if a page needs OCR
    try:
        for index in range(len(reader.pages)):
            if time.monotonic() > deadline:
                raise ExtractionError(
                    "EXTRACT_TIMEOUT", f"Reading this PDF took longer than {s.extract_timeout_seconds} s (stopped at page {index + 1})."
                )
            page_started = time.monotonic()
            text, ocr_used = native_text(reader, index), False
            if needs_ocr(text, s.ocr_min_chars):
                if pdf is None:
                    pdf = pdfium.PdfDocument(str(path))
                image = deskew(render_page(pdf, index, s.ocr_dpi, s.ocr_max_pixels), s.ocr_max_skew_degrees)
                ocr_text, confidence = ocr_image(image, s.ocr_lang, s.ocr_page_timeout_seconds, s.ocr_retry_confidence)
                if meaningful_chars(ocr_text) > meaningful_chars(text):
                    text, ocr_used = ocr_text, True
            result.pages.append(PageText(index + 1, text, ocr_used, time.monotonic() - page_started,
                                         round(confidence, 1) if ocr_used else None))
    finally:
        if pdf is not None:
            pdf.close()
    result.seconds = time.monotonic() - started
    logger.info(
        "Extracted %s: %d pages (%d with OCR) in %.1f s", path.name, result.page_count, result.ocr_page_count, result.seconds
    )
    return result
