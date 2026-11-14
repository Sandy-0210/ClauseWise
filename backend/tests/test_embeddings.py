"""Step 5.1 — embeddings (app/rag/embeddings.py). Uses the models cached by step 5.1; skipped if they aren't there."""

import logging
import math

import pytest

from app.rag.embeddings import cosine, get_embedder

MINILM = "sentence-transformers/all-MiniLM-L6-v2"
BGE = "BAAI/bge-small-en-v1.5"


def load(name: str):
    try:
        return get_embedder(name)
    except OSError as exc:  # not downloaded and no internet
        pytest.skip(f"Embedding model {name} is not available: {exc}")


@pytest.fixture(scope="module")
def minilm():
    return load(MINILM)


def test_vectors_have_384_numbers_and_length_one(minilm):
    (vector,) = minilm.embed_documents(["The monthly rent is Rs. 27,000."])
    assert minilm.dimension == 384 and len(vector) == 384
    assert math.isclose(math.sqrt(sum(x * x for x in vector)), 1.0, abs_tol=1e-5)  # normalised → cosine = dot product


def test_same_text_gives_the_same_vector(minilm):
    a, b = minilm.embed_documents(["Rent is due on the 5th.", "Rent is due on the 5th."])
    assert a == b and minilm.embed_documents(["Rent is due on the 5th."])[0] == a  # repeatable on the CPU


@pytest.mark.parametrize(
    ("question", "right", "wrong"),
    [
        ("When is the rent due?", "The monthly rent is payable on or before the 5th day of each month.",
         "Either party may terminate with two (2) months' written notice."),
        ("Will I get my deposit back?", "The security deposit of Rs. 1,50,000 is refundable within thirty (30) days.",
         "The Tenant shall pay all electricity and water bills."),
        ("Can I join a rival firm after I quit?", "For 24 months after leaving the Company, you shall not work for a competitor.",
         "You will be on probation for six (6) months."),
    ],
)
def test_meaning_not_words(minilm, question: str, right: str, wrong: str):
    """The question shares almost no words with the right passage, yet it is closer to it."""
    q = minilm.embed_query(question)
    r, w = minilm.embed_documents([right, wrong])
    assert cosine(q, r) > cosine(q, w) + 0.1


def test_minilm_has_no_query_prefix(minilm):
    assert minilm.query_prefix == ""
    assert minilm.embed_query("notice period") == minilm.embed_documents(["notice period"])[0]


def test_bge_puts_an_instruction_in_front_of_questions_only():
    bge = load(BGE)
    assert bge.query_prefix.startswith("Represent this sentence")
    assert bge.embed_query("notice period") != bge.embed_documents(["notice period"])[0]


def test_text_longer_than_the_model_limit_is_reported(minilm, caplog: pytest.LogCaptureFixture):
    long_text = "Rs. 1,50,000 " * 200  # numbers split into many tokens
    assert minilm.token_count(long_text) > minilm.max_tokens
    with caplog.at_level(logging.WARNING):
        minilm.embed_documents(["short", long_text])
    assert "longer than" in caplog.text and "[1]" in caplog.text


def test_nothing_to_embed(minilm):
    assert minilm.embed_documents([]) == []


def test_model_is_loaded_once(minilm):
    assert get_embedder(MINILM) is minilm


def test_cosine():
    assert cosine([1.0, 0.0], [1.0, 0.0]) == 1.0
    assert cosine([1.0, 0.0], [0.0, 2.0]) == 0.0
    assert math.isclose(cosine([1.0, 1.0], [2.0, 2.0]), 1.0)
    assert cosine([0.0, 0.0], [1.0, 0.0]) == 0.0
