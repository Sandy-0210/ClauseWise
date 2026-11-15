"""Step 6.3 — facts by rules (app/analysis/facts.py): exact values or nothing."""

import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.analysis.clauses import classify, split_clauses
from app.analysis.facts import add_duration, extract, find_parties, parse_amount, parse_date, parse_duration, payment_description, to_days
from app.models.enums import ContractType, EntityType, PaymentFrequency
from app.processing.clean import CleanPage, clean_pages
from app.processing.extract import extract_pdf

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def analysed(name: str, kind: str):
    pages = clean_pages([p.text for p in extract_pdf(SAMPLES / f"{name}.pdf").pages])
    return extract(pages, classify(split_clauses(pages), ContractType(kind)))


def by_type(facts) -> dict:
    out: dict = {}
    for f in facts:
        out.setdefault(f.entity_type, []).append(f.normalized_value)
    return out


# ---------- parsers ----------


@pytest.mark.parametrize(("text", "amount"), [
    ("Rs. 1,50,000", Decimal(150000)), ("a fee of ₹90,000 per month", Decimal(90000)), ("INR 20,000", Decimal(20000)),
    ("Rs.15,000", Decimal(15000)), ("Rs. 1,500.50", Decimal("1500.50")), ("Rs. 12,00,000 a year", Decimal(1200000)),
    ("ten percent (10%)", None), ("1,50,000 rupees", None),
])
def test_parse_amount(text: str, amount):
    assert parse_amount(text) == amount


@pytest.mark.parametrize(("text", "expected"), [
    ("starts on 1 March 2026", date(2026, 3, 1)), ("made on 29 Sept 2026", date(2026, 9, 29)), ("1st March, 2026", date(2026, 3, 1)),
    ("25 Nov 2025", date(2025, 11, 25)), ("2026-03-01", date(2026, 3, 1)), ("31 February 2026", None), ("the 5th of each month", None),
])
def test_parse_date(text: str, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("two (2) months' written notice", (2, "month")), ("ninety (90) days", (90, "day")), ("1 year", (1, "year")),
    ("six months", (6, "month")), ("twenty-four (24) hours", None), ("a period of eleven (11) months", (11, "month")),
])
def test_parse_duration(text: str, expected):
    assert parse_duration(text) == expected


def test_date_arithmetic():
    assert add_duration(date(2026, 8, 10), 2, "year") == date(2028, 8, 10)
    assert add_duration(date(2026, 1, 31), 1, "month") == date(2026, 2, 28)  # no 31 February
    assert to_days(2, "month") == 60 and to_days(1, "year") == 365


@pytest.mark.parametrize(("preamble", "parties"), [
    ('This Agreement is made between Mr. Ramesh Iyer, residing at 14 Temple Road (the "Landlord"), and Ms. Priya Sharma, residing '
     'at 88 Park Street (the "Tenant").', ["Ramesh Iyer", "Priya Sharma"]),
    ('between Pixel Works LLP, 22 MG Road ("Pixel Works"), and Northwind Analytics Private Limited, 7 Hill View',
     ["Pixel Works LLP", "Northwind Analytics Private Limited"]),
    ('To: Mr. Arjun Menon, 41 Lake View Road, Kochi 682016 Northwind Analytics Private Limited (the "Company") is pleased',
     ["Northwind Analytics Private Limited", "Arjun Menon"]),
    ("A letter with no parties at all.", []),
])
def test_find_parties(preamble: str, parties: list[str]):
    assert find_parties(preamble) == parties


# ---------- whole samples ----------


def test_rental_sample():
    facts, contract, payments = analysed("rental-agreement", "rental")
    found = by_type(facts)
    assert found[EntityType.PARTY] == ["Ramesh Iyer", "Priya Sharma"]
    assert (contract.effective_date, contract.expiry_date) == (date(2026, 3, 1), date(2027, 1, 31))
    assert (contract.notice_period_days, contract.auto_renewal, contract.governing_law) == (60, False, "India")  # "no automatic renewal"
    assert found[EntityType.SECURITY_DEPOSIT] == ["150000"] and found[EntityType.JURISDICTION] == ["Bengaluru"]
    deposit = next(f for f in facts if f.entity_type == EntityType.SECURITY_DEPOSIT)
    assert deposit.raw_value == "Rs. 1,50,000" and deposit.page == 1  # the user can check it
    rent = next(p for p in payments if p.amount == 27000)
    assert rent.frequency == PaymentFrequency.MONTHLY and "5th day of each month" in rent.due_rule
    assert {(int(p.amount), p.frequency) for p in payments} >= {(3000, PaymentFrequency.MONTHLY), (15000, PaymentFrequency.ONE_TIME),
                                                                (500, PaymentFrequency.OTHER)}  # 500 = per day of delay
    assert all(p.amount != 150000 for p in payments)  # the deposit is not a payment obligation


def test_employment_sample_picks_the_right_notice_and_no_false_expiry():
    facts, contract, payments = analysed("employment-offer", "employment")
    assert contract.notice_period_days == 90  # the NOTICE PERIOD clause, not the 15 days of probation
    assert contract.effective_date == date(2026, 10, 1)  # "starts on", not the letter's date
    assert contract.expiry_date is None  # "This offer is valid until 20 September 2026" is not the contract's end
    assert contract.contract_value == 1200000
    ctc = next(p for p in payments if p.amount == 1200000)
    assert ctc.frequency == PaymentFrequency.YEARLY  # "annual cost to company … paid monthly": the nearest word before wins


def test_nda_end_date_is_computed_from_its_duration():
    _, contract, payments = analysed("nda", "nda")
    assert contract.effective_date == date(2026, 8, 10)  # "starts on the date above" → the date it was made
    assert contract.expiry_date == date(2028, 8, 10)  # "continues for two (2) years"
    assert contract.notice_period_days is None and payments == []


def test_service_sample():
    _, contract, payments = analysed("service-agreement-mixed", "service")
    assert (contract.auto_renewal, contract.notice_period_days, contract.contract_value) == (True, 60, 240000)
    assert (contract.effective_date, contract.expiry_date) == (date(2026, 11, 1), date(2027, 10, 31))
    assert {(int(p.amount), p.frequency) for p in payments} == {(240000, PaymentFrequency.YEARLY), (20000, PaymentFrequency.MONTHLY)}
    monthly = next(p for p in payments if p.amount == 20000)
    assert "1st of each month" in monthly.due_rule  # taken from Annexure A, where the same payment is mentioned again


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is not installed")
def test_scanned_copy_gives_the_same_contract_fields():
    _, typed, _ = analysed("rental-agreement", "rental")
    _, scanned, _ = analysed("rental-agreement-scanned", "rental")
    assert scanned == typed


def test_nothing_written_means_nothing_guessed():
    pages = [CleanPage(1, "SHORT NOTE\nThe parties will talk.\n1. GENERAL\nWe agree to be friendly.")]
    facts, contract, payments = extract(pages, classify(split_clauses(pages)))
    assert facts == [] and payments == []
    assert (contract.effective_date, contract.expiry_date, contract.notice_period_days, contract.auto_renewal) == (None, None, None, None)


@pytest.mark.parametrize("before, title, expected", [
    ("The monthly rent is ", "RENT", "monthly rent"),
    ("Your annual cost to company is ", "COMPENSATION", "annual cost to company (compensation)"),  # was "cost company"
    ("If you leave within eighteen (18) months of joining, you shall repay ", "TRAINING BOND",
     "you shall repay (training bond)"),  # was "joining you repay" → llama3: "a one-time payment upon joining" (6.7)
    ("Minor repairs costing up to ", "MAINTENANCE AND UTILITIES", "minor repairs costing up to (maintenance and utilities)"),
    ("The annual fee is ", "FEES", "annual fee"),
    ("payable in monthly instalments of ", "FEES", "monthly instalments (fees)"),
    ("The fee is ", "PAYMENT", "fee (payment)"),
    ("", "RENT", "rent"),
])
def test_payment_description(before: str, title: str, expected: str):
    assert payment_description(before, title) == expected
