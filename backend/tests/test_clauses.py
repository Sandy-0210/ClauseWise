"""Step 6.2 — splitting contracts into clauses and classifying them (app/analysis/clauses.py)."""

import shutil
from pathlib import Path

import pytest

from app.analysis.clauses import CLASSIFY_SCHEMA, classify, heading, split_clauses, type_from_heading
from app.models.enums import ClauseType, ContractType, Importance
from app.processing.clean import CleanPage, clean_pages
from app.processing.extract import extract_pdf
from app.rag.llm import FakeLLM, LLMError

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
RENTAL_TITLES = ["TERM", "RENT", "SECURITY DEPOSIT", "MAINTENANCE AND UTILITIES", "RENT INCREASE", "USE OF PREMISES", "LOCK-IN PERIOD",
                 "INSPECTION", "TERMINATION AND NOTICE", "RENEWAL", "PAINTING ON EXIT", "GOVERNING LAW AND DISPUTES"]


def sample(name: str) -> list[CleanPage]:
    return clean_pages([p.text for p in extract_pdf(SAMPLES / f"{name}.pdf").pages])


# ---------- splitting ----------


def test_rental_sample_splits_into_its_12_clauses():
    clauses = split_clauses(sample("rental-agreement"))
    assert [c.title for c in clauses] == RENTAL_TITLES  # no title line, no preamble, no signature block
    assert [c.number for c in clauses] == [str(n) for n in range(1, 13)]
    lock_in = clauses[6]
    assert (lock_in.page_start, lock_in.page_end) == (1, 2)  # its last sentence continues on page 2
    assert lock_in.text.startswith("Neither party may terminate") and lock_in.text.endswith("deducted from the security deposit.")
    assert "IN WITNESS" not in clauses[-1].text and "Signature" not in clauses[-1].text


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is not installed")
def test_the_scanned_copy_splits_the_same_way():
    assert [c.title for c in split_clauses(sample("rental-agreement-scanned"))] == RENTAL_TITLES


def test_heading_styles():
    assert heading("7. LOCK-IN PERIOD") == ("7", "LOCK-IN PERIOD", "")
    assert heading("12 GOVERNING LAW") == ("12", "GOVERNING LAW", "")
    assert heading("12. TERMINATION. Either party may end it.") == ("12", "TERMINATION", "Either party may end it.")
    assert heading("RENT AND LATE PAYMENT") == (None, "RENT AND LATE PAYMENT", "")
    assert heading("ANNEXURE A - PAYMENT SCHEDULE") == (None, "ANNEXURE A - PAYMENT SCHEDULE", "")
    for not_a_heading in ["9.1 The Tenant shall pay on time.", "The rent is Rs. 27,000.", "2. the tenant pays", "RS. 500 PER DAY."]:
        assert heading(not_a_heading) is None


def test_numbered_sentences_stay_inside_their_clause():
    pages = [CleanPage(1, "LEASE DEED\nIntro text.\n9. TERMINATION\nEither party may end it.\n9.1 The Tenant must give notice.\n"
                          "10. RENEWAL\nNo renewal.")]
    clauses = split_clauses(pages)
    assert [c.title for c in clauses] == ["TERMINATION", "RENEWAL"]
    assert clauses[0].text == "Either party may end it.\n9.1 The Tenant must give notice."


def test_unnumbered_style_of_the_demo_contracts():
    pages = [CleanPage(1, "OFFICE LEASE — INDIRANAGAR STUDIO\nThis Agreement is made on 25 Nov 2025."),
             CleanPage(2, "RENT AND LATE PAYMENT\nThe Lessee shall pay a monthly rent of ₹90,000.\n"
                          "SECURITY DEPOSIT\nThe Lessee has paid ₹5,40,000."),
             CleanPage(3, "Schedules and definitions.")]
    clauses = split_clauses(pages)
    assert [(c.title, c.page_start, c.page_end) for c in clauses] == [("RENT AND LATE PAYMENT", 2, 2), ("SECURITY DEPOSIT", 2, 3)]


def test_no_headings_means_no_clauses():
    assert split_clauses([CleanPage(1, "Just a letter.\nWith two lines.")]) == []


# ---------- classifying ----------


@pytest.mark.parametrize(("title", "expected"), [
    ("TERM AND RENEWAL", ClauseType.RENEWAL), ("TERM", ClauseType.OTHER), ("TERMINATION AND NOTICE", ClauseType.TERMINATION),
    ("LOCK-IN PERIOD", ClauseType.TERMINATION), ("NOTICE PERIOD", ClauseType.TERMINATION), ("PROBATION", ClauseType.TERMINATION),
    ("SECURITY DEPOSIT", ClauseType.SECURITY_DEPOSIT), ("RENT", ClauseType.PAYMENT), ("RENT INCREASE", ClauseType.PAYMENT),
    ("TRAINING BOND", ClauseType.PAYMENT), ("PAINTING ON EXIT", ClauseType.MAINTENANCE), ("NON-COMPETE", ClauseType.NON_COMPETE),
    ("CONFIDENTIALITY AND INTELLECTUAL PROPERTY", ClauseType.INTELLECTUAL_PROPERTY),
    ("GOVERNING LAW AND DISPUTES", ClauseType.GOVERNING_LAW), ("LIMITATION OF LIABILITY", ClauseType.LIABILITY),
    ("PERSONAL GUARANTEE", ClauseType.LIABILITY), ("SERVICE LEVELS", ClauseType.WARRANTY),
    ("OWNERSHIP OF THE WORK", ClauseType.INTELLECTUAL_PROPERTY),
    ("ARBITRATION", ClauseType.DISPUTE_RESOLUTION), ("FORCE MAJEURE", ClauseType.FORCE_MAJEURE),
    ("ANNEXURE A - PAYMENT SCHEDULE", ClauseType.PAYMENT), ("INSPECTION", ClauseType.OTHER),
])
def test_heading_rules(title: str, expected: ClauseType):
    assert type_from_heading(title) == expected


def test_contract_type_context():
    assert type_from_heading("OBLIGATIONS", ContractType.NDA) == ClauseType.CONFIDENTIALITY
    assert type_from_heading("OBLIGATIONS", ContractType.RENTAL) is None  # elsewhere it means nothing on its own


def clause(title: str) -> list:
    return split_clauses([CleanPage(1, f"DEED\nIntro.\n1. {title}\nSome text about it.")])


def test_llm_decides_only_what_the_rules_cannot():
    fake = FakeLLM(['{"clause_type": "confidentiality"}'])
    (survival,) = classify(clause("SURVIVAL"), llm=fake)
    assert (survival.clause_type, survival.method, survival.confidence) == (ClauseType.CONFIDENTIALITY, "llm", 0.6)
    assert fake.calls[0]["json_schema"] == CLASSIFY_SCHEMA and "SURVIVAL" in fake.calls[0]["messages"][0]["content"]
    (rent,) = classify(clause("RENT"), llm=fake)
    assert (rent.method, len(fake.calls)) == ("rule", 1)  # the rule decided: no LLM call


@pytest.mark.parametrize("llm", [None, FakeLLM(["not json"]), FakeLLM(['{"clause_type": "banana"}']),
                                 FakeLLM(error=LLMError("LLM_UNAVAILABLE", "down"))])
def test_without_a_usable_llm_it_is_other(llm):
    (survival,) = classify(clause("SURVIVAL"), llm=llm)
    assert survival.clause_type == ClauseType.OTHER and survival.method == "rule" and survival.confidence < 0.5


def test_importance():
    clauses = classify(split_clauses(sample("rental-agreement")), ContractType.RENTAL)
    by_title = {c.title: c for c in clauses}
    assert by_title["LOCK-IN PERIOD"].importance == Importance.HIGH and by_title["GOVERNING LAW AND DISPUTES"].importance == Importance.LOW
    assert by_title["INSPECTION"].importance == Importance.LOW and by_title["PAINTING ON EXIT"].importance == Importance.MEDIUM
