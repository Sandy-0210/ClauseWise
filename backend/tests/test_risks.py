"""Step 6.4 — the red-flag checklist, the risk score and AI-suggested risks (app/analysis/risks.py)."""

import pytest

from app.analysis.clauses import classify, split_clauses
from app.analysis.pipeline import analyze
from app.analysis.risks import ai_risks, check_risks, risk_score
from app.analysis.types import ClauseResult, ContractFacts, RiskResult
from app.models.enums import ClauseType, ContractType, RiskCategory, RiskLevel
from app.processing.clean import CleanPage
from app.rag.llm import FakeLLM, LLMError


def risks_of(title: str, text: str, kind: ContractType | None = None, facts: ContractFacts | None = None) -> list[RiskResult]:
    clauses = classify(split_clauses([CleanPage(1, f"AGREEMENT\nIntro.\n1. {title}\n{text}")]), kind)
    return check_risks(clauses, facts or ContractFacts())


def one(title: str, text: str, **kw) -> RiskResult:
    (risk,) = risks_of(title, text, **kw)
    return risk


# ---------- each check ----------


def test_lock_in_needs_a_real_prohibition():
    risk = one("LOCK-IN PERIOD", "Neither party may terminate this Agreement during the first six (6) months. If the Tenant leaves "
                                 "during the lock-in period, the rent for the remaining months shall be deducted from the deposit.")
    assert (risk.key, risk.severity, risk.title) == ("lock_in", RiskLevel.MEDIUM, "Lock-in of 6 months")
    assert "rest of that period" in risk.explanation
    assert one("LOCK-IN", "The Lessee shall not terminate during the first twelve (12) months.").severity == RiskLevel.HIGH
    # 6.4's own bug: a notice clause that merely MENTIONS the lock-in is not a lock-in
    assert risks_of("TERMINATION AND NOTICE", "After the lock-in period, either party may terminate this Agreement by giving two "
                                              "(2) months' written notice.") == []


def test_per_day_late_fee_and_late_interest():
    fee = one("RENT", "If the rent is paid after the 10th day, the Tenant shall pay a late fee of Rs. 500 for each day of delay.")
    assert (fee.key, fee.title, fee.severity) == ("per_day_late_fee", "Late fee of Rs. 500 for every day", RiskLevel.MEDIUM)
    assert risks_of("RENT", "The monthly rent is Rs. 27,000, due on the 5th day of each month.") == []
    high = one("PAYMENT", "Any delay shall attract interest at the rate of 2% (two percent) per month.")
    assert (high.key, high.severity) == ("late_interest", RiskLevel.MEDIUM) and "24% a year" in high.title
    assert one("SCHEDULE", "Late payment: interest at 1.5% per month on overdue amounts.").severity == RiskLevel.LOW


def test_fixed_exit_charge():
    risk = one("PAINTING ON EXIT", "The Tenant shall pay for repainting when vacating, at a fixed charge of Rs. 15,000, regardless of "
                                   "the condition of the walls.")
    assert (risk.key, risk.title) == ("fixed_exit_charge", "Fixed exit charge of Rs. 15,000")
    assert risks_of("REPAIRS", "Minor repairs costing up to Rs. 2,000 each shall be paid by the Tenant.") == []


def test_non_compete_severity_grows_with_reach():
    broad = one("NON-COMPETE", "For twenty-four (24) months after leaving, you shall not work for any company in India that offers "
                               "data analytics services, in any role.")
    assert (broad.severity, broad.category) == (RiskLevel.HIGH, RiskCategory.LEGAL) and "Section 27" in broad.explanation
    narrow = one("NON-COMPETE", "For six (6) months after leaving, you shall not join Acme Analytics Pvt Ltd.")
    assert narrow.severity == RiskLevel.MEDIUM


def test_training_bond_compared_with_pay():
    text = "If you leave within eighteen (18) months of joining, you shall repay Rs. 2,00,000 towards training costs."
    assert one("TRAINING BOND", text, facts=ContractFacts(contract_value=1200000)).severity == RiskLevel.HIGH  # 2 months of pay
    assert one("TRAINING BOND", text, facts=ContractFacts(contract_value=6000000)).severity == RiskLevel.MEDIUM
    assert one("TRAINING BOND", text).severity == RiskLevel.MEDIUM  # pay unknown


def test_auto_renewal_uses_its_own_notice():
    risk = one("TERM AND RENEWAL", "It renews automatically for one (1) year unless either party gives sixty (60) days' written notice "
                                   "before the end of the term.", facts=ContractFacts(notice_period_days=7))
    assert risk.key == "auto_renewal" and "60 days before" in risk.explanation  # not the contract's 7-day notice
    after = one("AUTOMATIC RENEWAL", "This Lease shall stand automatically renewed at an enhanced rent of 10% unless notice of "
                                     "non-renewal is given at least 14 days before expiry.")
    assert "14 days before" in after.explanation and "10% increase" in after.title
    assert risks_of("RENEWAL", "This Agreement may be renewed by mutual written consent. There is no automatic renewal.") == []


@pytest.mark.parametrize("text", [
    "The Provider's total liability is limited to the fees paid in the three (3) months before the claim.",
    "The Provider's aggregate liability shall not exceed the fees paid by the Client in the three (3) months preceding the claim.",
])
def test_liability_cap_wordings(text: str):
    risk = one("LIABILITY", text)
    assert (risk.key, risk.title, risk.severity) == ("liability_cap", "Liability capped at 3 months of fees", RiskLevel.MEDIUM)


def test_liability_without_a_short_cap_is_fine():
    assert risks_of("LIABILITY", "Each party's liability is limited to the fees paid in the twelve (12) months before the claim.") == []


def test_guarantee_indemnity_data_price_rate_hiring():
    assert one("PERSONAL GUARANTEE", "The Guarantor unconditionally guarantees repayment of all amounts due.").severity == RiskLevel.HIGH
    assert one("INDEMNITY", "The Client shall indemnify the Provider against all claims.").key == "one_sided_indemnity"
    assert risks_of("INDEMNITY", "Each party shall indemnify the other against claims caused by its breach.") == []
    assert one("CONFIDENTIALITY AND DATA", "The Provider may process Client data using sub-processors located outside India.").key == \
        "data_outside_india"
    assert one("FEES", "Fees may increase by up to 8% each year.").severity == RiskLevel.LOW
    assert one("EMI AND INTEREST", "Interest is floating, linked to the bank's MCLR.").key == "floating_rate"
    hiring = one("NON-SOLICITATION", "Neither party shall solicit or hire the other's employees for twelve (12) months.")
    assert (hiring.key, hiring.severity) == ("non_solicitation", RiskLevel.MEDIUM)


@pytest.mark.parametrize(("title", "text"), [
    ("INSPECTION", "The Landlord may inspect the Premises at a reasonable time after giving at least twenty-four (24) hours' notice."),
    ("GOVERNING LAW", "This Agreement is governed by the laws of India, and the courts at Mumbai shall have exclusive jurisdiction."),
    ("CONFIDENTIAL INFORMATION", "Confidential Information means information marked confidential."),
    ("WORKING HOURS AND LEAVE", "You are entitled to twenty-four (24) days of paid leave per calendar year."),
    ("SERVICES", "The Provider shall maintain the Client's website, including backups every week."),
])
def test_fair_clauses_raise_nothing(title: str, text: str):
    assert risks_of(title, text) == []


# ---------- score ----------


def test_risk_score():
    risk = lambda level: RiskResult("k", "t", RiskCategory.OTHER, level, "e", 1)  # noqa: E731
    assert risk_score([]) == (0, RiskLevel.LOW)
    assert risk_score([risk(RiskLevel.MEDIUM)] * 3) == (58, RiskLevel.HIGH)  # 1 − 0.75³
    assert risk_score([risk(RiskLevel.LOW)]) == (10, RiskLevel.LOW)
    assert risk_score([risk(RiskLevel.CRITICAL), risk(RiskLevel.HIGH)]) == (84, RiskLevel.CRITICAL)
    assert risk_score([risk(RiskLevel.HIGH)] * 20)[0] == 100


# ---------- AI-suggested risks ----------

SURVIVAL = [CleanPage(1, "AGREEMENT\nIntro.\n1. PAYMENT TERMS\nThe Client pays within 90 days of the invoice.")]
REPLY = '{"risky": true, "severity": "medium", "category": "financial", "title": "Very long payment term", ' \
        '"explanation": "You wait 90 days to be paid.", "recommendation": "Ask for 30 days."}'


def test_ai_risks_are_off_by_default():
    fake = FakeLLM([REPLY])
    result = analyze(SURVIVAL, "freelance", llm=fake)
    assert all(r.source == "rule" for r in result.risks) and not any(c["json_schema"] and "risky" in c["json_schema"]["properties"]
                                                                    for c in fake.calls)


def test_ai_risks_when_switched_on():
    (risk,) = analyze(SURVIVAL, "freelance", llm=FakeLLM([REPLY]), ai_risks_too=True).risks
    assert (risk.source, risk.key, risk.severity, risk.clause_title) == ("llm", "ai", RiskLevel.MEDIUM, "PAYMENT TERMS")


@pytest.mark.parametrize("reply", [
    REPLY.replace('"medium"', '"low"'),  # too weak to show
    REPLY.replace("You wait 90 days", "You wait 120 days"),  # a number that isn't in the clause
    '{"risky": false, "severity": "low", "category": "other", "title": "", "explanation": "", "recommendation": ""}',
    "not json",
])
def test_ai_risks_are_filtered(reply: str):
    clauses = classify(split_clauses(SURVIVAL))
    assert ai_risks(FakeLLM([reply]), clauses, [], ContractType.FREELANCE) == []


def test_ai_failure_is_ignored():
    clauses = classify(split_clauses(SURVIVAL))
    assert ai_risks(FakeLLM(error=LLMError("LLM_UNAVAILABLE", "down")), clauses, [], None) == []


def test_one_sided_indemnity_names_who_pays_whom():
    """6.7: the generic wording let llama3 reverse it in summaries."""
    from app.analysis.risks import one_sided_indemnity
    clause = ClauseResult("INDEMNITY", ClauseType.INDEMNITY, "The Client shall indemnify and hold harmless the Provider against all "
                          "claims, losses and expenses arising out of the Client's use of the Services.", 1, 1)
    risk = one_sided_indemnity(clause, ContractFacts())
    assert risk.explanation == "Only the Client has to cover the Provider's losses and legal costs, not the other way round."
    vague = ClauseResult("INDEMNITY", ClauseType.INDEMNITY, "Indemnities are given to the supplier for third-party claims.", 1, 1)
    assert one_sided_indemnity(vague, ContractFacts()).explanation.startswith("Only one side")
