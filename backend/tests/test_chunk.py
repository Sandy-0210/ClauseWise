"""Step 4.4 — chunking (app/processing/chunk.py)."""

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.processing.chunk import chunk_document, estimate_tokens, make_vector_id
from app.processing.clean import CleanPage, clean_pages
from app.processing.extract import extract_pdf

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def settings(**changes) -> Settings:
    return get_settings().model_copy(update=changes)


def sentence(n: int) -> str:
    return f"Clause {n} says the Tenant shall pay item {n} on time."


def sample_chunks(name: str):
    return chunk_document(7, clean_pages([p.text for p in extract_pdf(SAMPLES / f"{name}.pdf").pages]))


# ---------- sizes, order, boundaries ----------


def test_short_document_is_one_chunk():
    chunks = chunk_document(1, [CleanPage(1, "The rent is Rs. 27,000 per month.")])
    assert len(chunks) == 1
    c = chunks[0]
    assert (c.chunk_index, c.content, c.page_start, c.page_end) == (0, "The rent is Rs. 27,000 per month.", 1, 1)


def test_no_text_gives_no_chunks():
    assert chunk_document(1, [CleanPage(1, ""), CleanPage(2, "  ")]) == []
    assert chunk_document(1, []) == []


def test_chunks_respect_the_size_and_cut_between_sentences():
    text = " ".join(sentence(n) for n in range(1, 80))  # one long paragraph, ~4,000 characters
    chunks = chunk_document(1, [CleanPage(1, text)], settings(chunk_size=500, chunk_overlap=100))
    assert len(chunks) > 5
    for c in chunks:
        assert len(c.content) <= 500
        assert c.content.endswith("on time.")  # every chunk ends at a sentence end
        assert re.match(r"^Clause \d+ says", c.content)  # …and starts at a sentence start
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_every_sentence_survives_in_order():
    text = "\n".join(sentence(n) for n in range(1, 60))
    chunks = chunk_document(1, [CleanPage(1, text)], settings(chunk_size=300, chunk_overlap=0))
    joined = "\n".join(c.content for c in chunks)
    assert joined == text  # without overlap, the chunks put back together are exactly the text


def test_overlap_repeats_the_end_of_the_previous_chunk():
    text = " ".join(sentence(n) for n in range(1, 40))
    chunks = chunk_document(1, [CleanPage(1, text)], settings(chunk_size=400, chunk_overlap=120))
    for previous, current in zip(chunks, chunks[1:], strict=False):
        first_sentence = re.match(r"^.*?on time\.", current.content).group(0)
        assert first_sentence in previous.content  # the new chunk starts with the old one's last sentence
        assert len(first_sentence) <= 120


def test_a_huge_word_is_cut_hard():
    chunks = chunk_document(1, [CleanPage(1, "x" * 2500)], settings(chunk_size=1000, chunk_overlap=0))
    assert [len(c.content) for c in chunks] == [1000, 1000, 500]


def test_abbreviation_is_not_a_cut_point():
    """'Rs. 15,000' must stay together, even when a cut is needed nearby."""
    filler = " ".join(f"Word{n}" for n in range(60))
    text = f"{filler} the fee is Rs. 15,000 per visit and more {filler}."
    chunks = chunk_document(1, [CleanPage(1, text)], settings(chunk_size=400, chunk_overlap=80))
    assert not any(c.content.endswith("Rs.") or c.content.startswith("15,000") for c in chunks)


def test_heading_stays_with_its_clause():
    body = " ".join(f"The deposit rule {n} applies." for n in range(12))  # ~330 characters
    text = f"{body}\n{body}\n8. INSPECTION\nThe Landlord may inspect the Premises with notice."
    chunks = chunk_document(1, [CleanPage(1, text)], settings(chunk_size=700, chunk_overlap=0))
    assert not any(c.content.endswith("8. INSPECTION") for c in chunks)
    assert any(c.content.startswith("8. INSPECTION\nThe Landlord may inspect") for c in chunks)


# ---------- pages ----------


def test_page_ranges_follow_the_text():
    pages = [CleanPage(1, sentence(1) * 3), CleanPage(2, ""), CleanPage(3, sentence(3) * 3)]  # a blank page in between
    chunks = chunk_document(1, pages, settings(chunk_size=300, chunk_overlap=0))
    assert [(c.page_start, c.page_end) for c in chunks] == [(1, 1), (3, 3)]


def test_chunk_across_a_page_break_has_both_pages_and_one_sentence():
    pages = [CleanPage(1, "The rent for the remaining months shall be", continues=True), CleanPage(2, "deducted from the deposit.")]
    (chunk,) = chunk_document(1, pages)
    assert chunk.content == "The rent for the remaining months shall be deducted from the deposit."
    assert (chunk.page_start, chunk.page_end) == (1, 2)


def test_rental_sample():
    chunks = sample_chunks("rental-agreement")
    assert len(chunks) == 5 and all(len(c.content) <= 900 for c in chunks)
    assert [(c.page_start, c.page_end) for c in chunks] == [(1, 1), (1, 1), (1, 2), (1, 2), (2, 2)]
    lock_in = next(c for c in chunks if "remaining lock-in months shall be deducted from the security deposit" in c.content)
    assert (lock_in.page_start, lock_in.page_end) == (1, 2)  # the sentence that crosses the page break, whole
    painting = next(c for c in chunks if "PAINTING ON EXIT" in c.content)
    assert "fixed charge of Rs. 15,000" in painting.content  # the risky clause and its amount stay together


@pytest.mark.parametrize("name", ["rental-agreement", "nda", "employment-offer", "service-agreement-mixed"])
def test_samples_lose_no_words(name: str):
    pages = clean_pages([p.text for p in extract_pdf(SAMPLES / f"{name}.pdf").pages])
    chunks = chunk_document(7, pages)
    words_in_chunks = {w for c in chunks for w in c.content.split()}
    assert {w for p in pages for w in p.text.split()} <= words_in_chunks


# ---------- ids, tokens, settings ----------


def test_vector_ids_are_unique_stable_and_fit_the_column():
    chunks = sample_chunks("rental-agreement")
    ids = [c.vector_id for c in chunks]
    assert len(set(ids)) == len(ids) and all(len(i) <= 64 for i in ids)
    assert ids == [c.vector_id for c in sample_chunks("rental-agreement")]  # same input → same ids
    assert make_vector_id(8, 0, "text") != make_vector_id(7, 0, "text")  # another document → another id
    assert make_vector_id(7, 0, "text") != make_vector_id(7, 0, "text!")  # changed text → new id


def test_token_estimate():
    assert estimate_tokens("The rent is Rs. 27,000.") == 9  # The rent is Rs . 27 , 000 .
    assert sample_chunks("nda")[0].token_count > 100


def test_overlap_must_be_less_than_half_the_chunk_size():
    with pytest.raises(ValidationError, match="CHUNK_OVERLAP"):
        Settings(chunk_size=400, chunk_overlap=200)  # type: ignore[call-arg]


def test_a_page_break_is_a_boundary_unless_the_sentence_continues():
    pages = [CleanPage(1, "RENT\nThe rent is Rs. 90,000."), CleanPage(2, "RENEWAL\nThe lease renews for 11 months."),
             CleanPage(3, "The rent for the remaining months shall be", continues=True), CleanPage(4, "deducted from the deposit.")]
    chunks = chunk_document(1, pages)
    assert [(c.page_start, c.page_end) for c in chunks] == [(1, 1), (2, 2), (3, 4)]  # short pages are NOT packed together
    assert chunks[2].content == "The rent for the remaining months shall be deducted from the deposit."
