"""Step 4.3 — text cleaning (app/processing/clean.py): each rule on its own, then the real samples."""

import difflib
import shutil
from pathlib import Path

import pytest

from app.processing.clean import clean_pages, join_hyphenated, normalize_chars, to_paragraphs
from app.processing.extract import extract_pdf

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def one_page(text: str) -> str:
    return clean_pages([text])[0].text


# ---------- characters ----------


def test_ligatures_invisible_and_control_characters():
    assert normalize_chars("the ﬁnal ﬂat o­ﬃce") == "the final flat office"
    assert normalize_chars("rent\x00 due​ now") == "rent due now"
    assert normalize_chars("Rs. 15,000\t paid") == "Rs. 15,000 paid"
    assert normalize_chars("a    b\r\nc") == "a b\nc"


def test_curly_quotes_become_straight_but_rupee_and_accents_stay():
    assert normalize_chars("two (2) months’ “notice”") == "two (2) months' \"notice\""
    assert normalize_chars("₹1,50,000 café किराया") == "₹1,50,000 café किराया"


# ---------- headers, footers, page numbers ----------


def test_repeated_header_and_page_footer_removed_and_sentence_continues():
    pages = clean_pages([
        "ACME LTD - Lease 2026\nThe rent shall be\npaid monthly.\nPage 1 of 2",
        "ACME LTD - Lease 2026\nThe deposit shall be refunded in\nPage 2 of 2",
    ])  # fmt: skip
    assert pages[0].text == "The rent shall be paid monthly."
    assert pages[1].text == "The deposit shall be refunded in"
    assert not pages[0].continues  # ends a sentence


def test_ocr_variations_of_a_header_still_count_as_repeated():
    header = "SAMPLE (FICTIONAL) - Residential Rental Agreement - Flat 302"
    pages = clean_pages([f"{header}\nFirst page text.", f"{header.replace('l', '1', 1)}\nSecond page text.", f"{header}\nThird."])
    assert [p.text for p in pages] == ["First page text.", "Second page text.", "Third."]


def test_a_line_on_only_one_page_is_kept():
    pages = clean_pages(["RENTAL AGREEMENT\nThe term is 11 months.", "Signed by both parties."])
    assert pages[0].text.startswith("RENTAL AGREEMENT")


@pytest.mark.parametrize("footer", ["Page 3", "Page 3 of 10", "page 3/10", "3", "- 3 -", "— 3 —", "3 / 10", "p. 3"])
def test_page_number_styles(footer: str):
    assert one_page(f"The rent is due monthly.\n{footer}") == "The rent is due monthly."


def test_numbers_inside_the_page_are_not_page_numbers():
    text = "The deposit is:\n150000\nand is refundable.\nThe term ends in 2027."
    assert "150000" in one_page(text)


# ---------- OCR junk ----------


def test_ocr_junk_lines_and_stray_symbols():
    assert one_page("| The Landlord may enter. |\n;\n____\n~ The Tenant shall pay.") == "The Landlord may enter.\nThe Tenant shall pay."


# ---------- lines → paragraphs ----------


def test_wrapped_lines_join_into_one_paragraph():
    assert to_paragraphs(["The Tenant shall pay the rent", "on or before the 5th day", "of each month."]) == [
        "The Tenant shall pay the rent on or before the 5th day of each month."
    ]


def test_headings_numbered_clauses_bullets_and_labels_start_paragraphs():
    lines = ["3. SECURITY DEPOSIT", "The deposit is Rs. 1,50,000", "• refundable", "Landlord: R. Iyer", "Tenant: P. Sharma"]
    assert to_paragraphs(lines) == lines  # each one stays a paragraph of its own


def test_inline_brackets_and_numbers_do_not_start_paragraphs():
    """'(24) hours' and '411001 (Pune)' at a line start are wrapped text, not list items or clauses."""
    assert to_paragraphs(["at least twenty-four", "(24) hours' notice."]) == ["at least twenty-four (24) hours' notice."]
    assert to_paragraphs(["Baner Road, Pune", "411001 (\"Northwind\")."]) == ["Baner Road, Pune 411001 (\"Northwind\")."]


def test_abbreviations_do_not_end_sentences():
    assert to_paragraphs(["a fixed charge of Rs.", "15,000 on exit."]) == ["a fixed charge of Rs. 15,000 on exit."]
    assert to_paragraphs(["Flat No.", "302, Lakeview."]) == ["Flat No. 302, Lakeview."]


def test_sentence_end_at_line_end_starts_a_new_paragraph():
    """Without layout we can't tell; splitting is the safe choice (two paragraphs are never glued)."""
    assert to_paragraphs(["The term is 11 months.", "The rent is Rs. 27,000."]) == ["The term is 11 months.", "The rent is Rs. 27,000."]


def test_blank_lines_end_paragraphs():
    assert to_paragraphs(["Signed by the Landlord", "", "Signed by the Tenant"]) == ["Signed by the Landlord", "Signed by the Tenant"]


@pytest.mark.parametrize(
    ("first", "second", "joined"),
    [
        ("termi-", "nation of the lease", "termination of the lease"),
        ("self-", "employed", "self-employed"),
        ("twenty-", "four hours", "twenty-four hours"),
        ("lock-", "in period", "lock-in period"),
    ],
)
def test_line_end_hyphens(first: str, second: str, joined: str):
    assert join_hyphenated(first, second) == joined


def test_hyphen_before_a_capital_or_a_number_is_kept_as_is():
    assert join_hyphenated("Rs. 500 -", "Late fee") is None
    assert join_hyphenated("pre-", "2026 terms") is None
    assert to_paragraphs(["the agreement shall termi-", "nate on notice."]) == ["the agreement shall terminate on notice."]


def test_page_continues_flag():
    pages = clean_pages(["Header A\nthe rent for the remaining months shall be\nPage 1", "Header A\ndeducted from the deposit.\nPage 2"])
    assert pages[0].continues and not pages[1].continues
    pages = clean_pages(["Header A\nThe rent is due.\nPage 1", "Header A\n8. INSPECTION\nPage 2"])
    assert not pages[0].continues


def test_empty_pages_stay_empty():
    pages = clean_pages(["Some text here.", "", "  \n \x00 "])
    assert [p.page_number for p in pages] == [1, 2, 3]
    assert pages[1].text == "" and pages[2].text == ""


# ---------- the real samples ----------


def cleaned_document(name: str) -> str:
    pages = clean_pages([p.text for p in extract_pdf(SAMPLES / f"{name}.pdf").pages])
    return "".join(p.text + (" " if p.continues else "\n") for p in pages if p.text).strip()


def paragraph_score(name: str) -> tuple[float, float]:
    truth = (SAMPLES / "ground-truth" / f"{name}.txt").read_text().strip()
    text = cleaned_document(name)
    produced = set(text.split("\n"))
    exact = sum(p in produced for p in truth.split("\n")) / len(truth.split("\n"))
    words = difflib.SequenceMatcher(None, truth.split(), text.split(), autojunk=False).ratio()
    return exact, words


@pytest.mark.parametrize(("name", "min_exact"), [("rental-agreement", 1.0), ("nda", 1.0), ("employment-offer", 0.9)])
def test_typed_samples_rebuild_the_original_paragraphs(name: str, min_exact: float):
    exact, words = paragraph_score(name)
    assert words == 1.0  # every word, in order, no header/footer left
    assert exact >= min_exact  # employment: "To: …address" + next sentence are joined (no full stop between them)


def test_sentence_split_across_pages_is_joined_back():
    text = cleaned_document("rental-agreement")
    assert "the rent for the remaining lock-in months shall be deducted from the security deposit." in text
    assert "SAMPLE (FICTIONAL)" not in text and "Page 1 of 2" not in text


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is not installed")
def test_scanned_sample_after_cleaning():
    exact, words = paragraph_score("rental-agreement-scanned")
    assert words > 0.98 and exact > 0.8  # the rest are OCR misreads ("lyer"), not cleaning
