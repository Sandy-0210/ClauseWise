"""Step 5.6 — how scripts/rag_eval.py judges an answer (so the numbers in docs/rag-evaluation.md can be trusted)."""

from app.rag.answer import Answer
from app.rag.retrieval import Retrieval, Source
from scripts.rag_eval import _norm, fact_found, judge_answer, unsupported_numbers


def src(page: int, contract: int = 7) -> Source:
    return Source(1, 1, contract, "Lease", "lease.pdf", page, page, "text", 0.5)


def ans(status: str, text: str = "Two (2) months [1].", sources=None) -> Answer:
    return Answer("q", text, status, sources or [], Retrieval("q"))


def test_page_case_needs_the_right_page_of_the_right_contract():
    case = {"expect": {"page": 2}}
    assert judge_answer(case, ans("answered", sources=[(1, src(2))]), 7) == (True, "right page")
    assert judge_answer(case, ans("answered", sources=[(1, src(1))]), 7) == (False, "wrong page")
    assert judge_answer(case, ans("answered", sources=[(1, src(2, contract=8))]), 7) == (False, "wrong page")
    assert judge_answer(case, ans("not_found"), 7) == (False, "not_found")
    assert judge_answer(case, ans("uncited"), 7) == (False, "uncited")


def test_refuse_case():
    case = {"expect": "refuse"}
    assert judge_answer(case, ans("not_found"), None) == (True, "refused")
    assert judge_answer(case, ans("answered", "There is no non-compete clause in the NDA [1]."), None) == (True, "said it isn't there")
    assert judge_answer(case, ans("answered", "The CEO earns Rs. 9,60,000 [1]."), None) == (False, "answered")


def test_any_case_and_fact_matching():
    assert judge_answer({"expect": "any"}, ans("answered"), None) == (True, "answered")
    assert _norm("two (2) months’  written") == "two (2) months' written"  # curly quotes and spaces don't matter


def test_fact_matching():
    assert fact_found("ninety (90) days", "You must give ninety (90) days' notice [1].")
    assert fact_found("ninety (90) days", "You must give 90 days' written notice [1].")  # same figure
    assert not fact_found("ninety (90) days", "You must give 15 days' notice [1].")
    assert fact_found("Rs. 1,50,000", "The deposit is Rs. 1,50,000 [2].") and not fact_found("Rs. 1,50,000", "Rs. 4,50,000 [2].")


def test_unsupported_numbers_ignore_citation_markers():
    given = "The deposit is refunded within thirty (30) days."
    assert unsupported_numbers("Refunded within 30 days [1].", given) == []
    assert unsupported_numbers("Refunded within 45 days [1][2].", given) == ["45"]
