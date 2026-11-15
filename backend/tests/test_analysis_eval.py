"""Step 6.1 — the analysis evaluation's scoring (scripts/analysis_eval.py), so its numbers can be trusted."""

import json
from datetime import date
from decimal import Decimal

from app.analysis.types import AnalysisResult, ClauseResult, ContractFacts, FactResult, PaymentResult, RiskResult
from app.models.enums import ClauseType, EntityType, PaymentFrequency, RiskCategory, RiskLevel
from scripts.analysis_eval import TRUTH, norm_title, same_value, score_clauses, score_contract, score_facts, score_payments, score_risks

RENTAL = next(s for s in json.loads(TRUTH.read_text())["samples"] if s["name"] == "rental-agreement")


def perfect(truth: dict) -> AnalysisResult:
    """An analysis that matches the annotation exactly."""
    c = truth["contract"]
    return AnalysisResult(
        clauses=[ClauseResult(x["title"], ClauseType(x["types"][0]), "text", x["page"], x["page"]) for x in truth["clauses"]],
        facts=[FactResult(EntityType(f["type"]), f["type"], f["value"], f["value"], 1) for f in truth["facts"]],
        payments=[PaymentResult(p["description"], Decimal(p["amount"]), PaymentFrequency(p["frequency"]), 1) for p in truth["payments"]],
        risks=[RiskResult("rule", r["clause"], RiskCategory.FINANCIAL, RiskLevel(r["min_severity"]), "why", 1, r["clause"])
               for r in truth["risks"]["required"]],
        contract=ContractFacts(effective_date=date.fromisoformat(c["effective_date"]), expiry_date=date.fromisoformat(c["expiry_date"]),
                               auto_renewal=c["auto_renewal"], notice_period_days=c["notice_period_days"],
                               governing_law=c["governing_law"]),
    )


def test_a_perfect_analysis_scores_100_percent():
    result = perfect(RENTAL)
    found, typed, paged = score_clauses(RENTAL, result)
    assert (found.recall, found.precision, typed.recall, paged.recall) == (1, 1, 1, 1)
    assert score_facts(RENTAL, result).recall == 1 and score_facts(RENTAL, result).precision == 1
    assert score_contract(RENTAL, result).recall == 1
    assert score_payments(RENTAL, result).recall == 1 and score_payments(RENTAL, result).precision == 1
    risks, alarms = score_risks(RENTAL, result)
    assert (risks.recall, risks.precision, alarms.found) == (1, 1, 0)


def test_mistakes_are_counted():
    result = perfect(RENTAL)
    result.clauses[1].clause_type = ClauseType.TERMINATION  # RENT is not termination
    result.clauses.append(ClauseResult("WITNESSES", ClauseType.OTHER, "text", 2, 2))
    result.facts[0].normalized_value = result.facts[0].raw_value = "Someone Else"
    result.payments[0].frequency = PaymentFrequency.YEARLY
    result.payments.append(PaymentResult("late fee", Decimal(500), PaymentFrequency.OTHER, 1))  # optional: not wrong
    result.risks[0].severity = RiskLevel.LOW  # lock-in needs at least medium
    result.risks.append(RiskResult("rule", "Landlord may inspect", RiskCategory.OTHER, RiskLevel.LOW, "x", 2, "INSPECTION"))
    result.contract.auto_renewal = True

    found, typed, _ = score_clauses(RENTAL, result)
    assert found.wrong == 1 and typed.found == typed.total - 1 and "RENT: termination" in typed.mistakes[0]
    facts = score_facts(RENTAL, result)
    assert facts.found == facts.total - 1 and facts.wrong == 1
    payments = score_payments(RENTAL, result)
    assert payments.found == payments.total - 1 and payments.wrong == 1  # the yearly rent; the late fee is optional
    risks, alarms = score_risks(RENTAL, result)
    assert risks.found == risks.total - 1 and "only low" in risks.misses[0] and alarms.found == 1
    assert score_contract(RENTAL, result).found == score_contract(RENTAL, result).total - 1


def test_title_and_value_matching():
    assert norm_title("7. Lock-in period") == norm_title("LOCK-IN PERIOD") == "LOCK-IN PERIOD"
    assert norm_title("ANNEXURE A - PAYMENT SCHEDULE") == "ANNEXURE A - PAYMENT SCHEDULE"
    assert same_value("India", "the laws of India") and same_value("150000", Decimal("150000.00"))
    assert not same_value("150000", "1500000") and not same_value("2027-01-31", "2027-01-30")
    assert same_value("2027-01-31", date(2027, 1, 31))
