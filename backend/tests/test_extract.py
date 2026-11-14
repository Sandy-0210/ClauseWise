"""
Step 4.2 — text extraction with OCR fallback (app/processing/extract.py).

Uses the sample contracts in backend/samples (made by scripts/make_samples.py) and their
ground-truth text. OCR tests need Tesseract (`brew install tesseract`); they are skipped without it.
"""

import difflib
import io
import re
import shutil
from pathlib import Path

import pytest
from fpdf import FPDF
from PIL import Image
from pypdf import PdfWriter

from app.core.config import get_settings
from app.core.storage import pdf_bytes_for_tests
from app.processing import extract
from app.processing.extract import ExtractionError, extract_pdf, meaningful_chars, render_page

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
needs_tesseract = pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is not installed")


def settings(**changes):
    return get_settings().model_copy(update=changes)


def write(tmp_path: Path, data: bytes, name: str = "doc.pdf") -> Path:
    path = tmp_path / name
    path.write_bytes(data)
    return path


def body_only(text: str) -> str:
    """Drop the repeated header and the 'Page X of Y' footer (that is step 4.3's job)."""
    return "\n".join(
        line for line in text.splitlines() if not line.startswith("SAMPLE (FICTIONAL)") and not re.fullmatch(r"\s*Page \d+ of \d+\s*", line)
    )


def word_similarity(truth: str, found: str) -> float:
    return difflib.SequenceMatcher(None, truth.split(), found.split(), autojunk=False).ratio()


def text_pdf(text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.multi_cell(0, 8, text)
    return bytes(pdf.output())


# ---------- typed PDFs: pypdf only ----------


@pytest.mark.parametrize("name", ["rental-agreement", "nda", "employment-offer"])
def test_typed_pdf_needs_no_ocr(name: str):
    result = extract_pdf(SAMPLES / f"{name}.pdf")
    assert result.page_count == 2
    assert result.ocr_page_count == 0 and not result.is_scanned
    truth = (SAMPLES / "ground-truth" / f"{name}.txt").read_text()
    found = body_only("\n".join(p.text for p in result.pages))
    assert word_similarity(truth, found) > 0.99  # typed text comes out exactly (only line breaks differ)


def test_pages_are_numbered_from_one_and_keep_raw_text():
    result = extract_pdf(SAMPLES / "rental-agreement.pdf")
    assert [p.page_number for p in result.pages] == [1, 2]
    assert result.pages[0].text.startswith("SAMPLE (FICTIONAL)")  # raw: the header is still there (cleaned in 4.3)
    assert result.pages[1].char_count == len(result.pages[1].text) > 0


# ---------- scanned and mixed PDFs: OCR ----------


@needs_tesseract
def test_scanned_pdf_is_read_with_ocr():
    result = extract_pdf(SAMPLES / "rental-agreement-scanned.pdf")
    assert result.page_count == 2 and result.ocr_page_count == 2 and result.is_scanned
    truth = (SAMPLES / "ground-truth" / "rental-agreement-scanned.txt").read_text()
    found = body_only("\n".join(p.text for p in result.pages))
    assert word_similarity(truth, found) > 0.95  # measured 0.99 in step 4.1 with the despeckle filter


@needs_tesseract
def test_mixed_pdf_uses_ocr_only_where_needed():
    result = extract_pdf(SAMPLES / "service-agreement-mixed.pdf")
    typed, scanned = result.pages
    assert not typed.ocr_used and scanned.ocr_used
    assert "ANNEXURE A" in scanned.text and "Rs. 20,000" in scanned.text
    truth = (SAMPLES / "ground-truth" / "service-agreement-mixed.txt").read_text()
    assert word_similarity(truth[truth.index("ANNEXURE"):], scanned.text) > 0.95


@needs_tesseract
def test_blank_page_gives_empty_text(tmp_path: Path):
    result = extract_pdf(write(tmp_path, pdf_bytes_for_tests(pages=1)))
    assert result.pages[0].text.strip() == "" and not result.pages[0].ocr_used


@needs_tesseract
def test_short_typed_page_keeps_its_own_text(tmp_path: Path):
    """A signature page has < 50 characters, so OCR runs — but the exact typed text must win a tie."""
    result = extract_pdf(write(tmp_path, text_pdf("Signed: R. Iyer")))
    assert result.pages[0].text.strip() == "Signed: R. Iyer"
    assert not result.pages[0].ocr_used


def test_meaningful_chars_ignores_spaces_and_symbols():
    assert meaningful_chars("  \x00\x00 --- | ;\n") == 0
    assert meaningful_chars("Rs. 20,000") == 7


# ---------- problems with the file ----------


def test_password_protected(tmp_path: Path):
    with pytest.raises(ExtractionError) as err:
        extract_pdf(write(tmp_path, pdf_bytes_for_tests(password="secret")))
    assert err.value.code == "PDF_PASSWORD_PROTECTED"


def test_empty_user_password_still_opens(tmp_path: Path):
    """'Encrypted' only against editing (owner password), opens without one: must not be refused."""
    writer = PdfWriter(clone_from=io.BytesIO(text_pdf("Rent is due on the fifth day of each month, every month.")))
    writer.encrypt(user_password="", owner_password="owner-only")
    buffer = io.BytesIO()
    writer.write(buffer)
    result = extract_pdf(write(tmp_path, buffer.getvalue()))
    assert "fifth day" in result.pages[0].text


def test_damaged(tmp_path: Path):
    with pytest.raises(ExtractionError) as err:
        extract_pdf(write(tmp_path, b"%PDF-1.7\nthis is not really a pdf"))
    assert err.value.code == "PDF_DAMAGED"


def test_too_many_pages(tmp_path: Path):
    with pytest.raises(ExtractionError) as err:
        extract_pdf(write(tmp_path, pdf_bytes_for_tests(pages=3)), settings(max_pdf_pages=2))
    assert err.value.code == "PDF_TOO_MANY_PAGES" and "limit is 2" in err.value.message


def test_tesseract_missing_fails_scans_with_a_clear_code(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(extract.pytesseract.pytesseract, "tesseract_cmd", "/nonexistent/tesseract")
    with pytest.raises(ExtractionError) as err:
        extract_pdf(SAMPLES / "rental-agreement-scanned.pdf")
    assert err.value.code == "OCR_UNAVAILABLE"
    assert extract_pdf(SAMPLES / "nda.pdf").page_count == 2  # typed PDFs don't need Tesseract at all


def test_ocr_timeout(monkeypatch: pytest.MonkeyPatch):
    def too_slow(*args, **kwargs):
        raise RuntimeError("Tesseract process timeout")  # what pytesseract raises when it kills tesseract

    monkeypatch.setattr(extract.pytesseract, "image_to_data", too_slow)
    with pytest.raises(ExtractionError) as err:
        extract_pdf(SAMPLES / "rental-agreement-scanned.pdf", settings(ocr_page_timeout_seconds=5))
    assert err.value.code == "OCR_TIMEOUT" and "5 s" in err.value.message


@needs_tesseract
def test_ocr_confidence_is_reported():
    result = extract_pdf(SAMPLES / "service-agreement-mixed.pdf")
    typed, scanned = result.pages
    assert typed.ocr_confidence is None  # pypdf's text, no OCR
    assert scanned.ocr_confidence is not None and scanned.ocr_confidence > 85  # a clean sample scan


def test_low_confidence_page_is_read_again_and_the_better_reading_wins(monkeypatch: pytest.MonkeyPatch):
    readings = iter([("Rent is R5. 27,0O0", 60.0), ("Rent is Rs. 27,000", 93.0)])
    calls = []
    monkeypatch.setattr(extract, "_tesseract", lambda image, lang, timeout: calls.append(1) or next(readings))
    assert extract.ocr_image(Image.new("L", (50, 50), 255), "eng", 5, retry_below=85) == ("Rent is Rs. 27,000", 93.0)
    assert len(calls) == 2


def test_confident_page_is_read_once(monkeypatch: pytest.MonkeyPatch):
    calls = []
    monkeypatch.setattr(extract, "_tesseract", lambda image, lang, timeout: calls.append(1) or ("Clear text", 95.0))
    assert extract.ocr_image(Image.new("L", (50, 50), 255), "eng", 5, retry_below=85) == ("Clear text", 95.0)
    assert len(calls) == 1


def test_a_worse_second_reading_is_ignored(monkeypatch: pytest.MonkeyPatch):
    readings = iter([("First reading", 70.0), ("Second reading", 60.0)])
    monkeypatch.setattr(extract, "_tesseract", lambda image, lang, timeout: next(readings))
    assert extract.ocr_image(Image.new("L", (50, 50), 255), "eng", 5)[0] == "First reading"


def test_whole_document_deadline(monkeypatch: pytest.MonkeyPatch):
    clock = iter(range(0, 10_000, 100))  # every call to the clock: 100 s later
    monkeypatch.setattr(extract.time, "monotonic", lambda: next(clock))
    with pytest.raises(ExtractionError) as err:
        extract_pdf(SAMPLES / "nda.pdf", settings(extract_timeout_seconds=150))
    assert err.value.code == "EXTRACT_TIMEOUT" and "page 2" in err.value.message


def rendered_nda_page() -> Image.Image:
    pdf = extract.pdfium.PdfDocument(str(SAMPLES / "nda.pdf"))
    try:
        return render_page(pdf, 0, dpi=150, max_pixels=40_000_000)
    finally:
        pdf.close()


@pytest.mark.parametrize("tilt", [3.0, -2.0, 4.5])
def test_skew_angle_finds_the_tilt(tilt: float):
    tilted = rendered_nda_page().rotate(tilt, resample=Image.Resampling.BICUBIC, fillcolor=255)
    assert abs(extract.skew_angle(tilted) + tilt) <= 0.5  # rotating back by -tilt levels it


def test_straight_page_is_not_rotated():
    page = rendered_nda_page()
    assert extract.deskew(page, limit=5) is page  # same object: nothing done
    assert extract.deskew(page.rotate(3, fillcolor=255), limit=0) is not None  # limit 0 = deskew off


@needs_tesseract
def test_tilted_scan_keeps_its_amounts(tmp_path: Path):
    """Step 4.7's finding: at 3° Tesseract read 'Rs. 1,50,000' as 'Rs. 4,50,000'. Deskewing fixes it."""
    from scripts.make_samples import FIXED_DATE, scan_pages

    pages = [im.rotate(3, resample=Image.Resampling.BICUBIC, fillcolor=255) for im in scan_pages(SAMPLES / "rental-agreement.pdf")]
    path = tmp_path / "tilted.pdf"
    pages[0].save(path, "PDF", save_all=True, append_images=pages[1:], resolution=200, creationDate=FIXED_DATE.timetuple())
    text = re.sub(r"\s+", " ", " ".join(p.text for p in extract_pdf(path).pages))  # an amount may wrap onto the next line
    assert "Rs. 1,50,000" in text and "Rs. 15,000" in text


def test_oversized_page_is_rendered_smaller():
    pdf = extract.pdfium.PdfDocument(str(SAMPLES / "nda.pdf"))
    try:
        image = render_page(pdf, 0, dpi=300, max_pixels=1_000_000)  # A4 at 300 DPI would be ~8.7 million
    finally:
        pdf.close()
    assert image.width * image.height <= 1_000_000
    assert image.mode == "L"
