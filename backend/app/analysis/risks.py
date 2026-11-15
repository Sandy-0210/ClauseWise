"""
Step 6.4 — red flags: a checklist of terms that commonly hurt the person who signs, plus a risk score.

Each check looks at clauses of a certain kind for specific wording and, when it fires, says in plain
English what the risk is, how serious, and what to do. Severity grows with the numbers the clause
contains (a 24-month non-compete is worse than a 6-month one). The checks are written from the point
of view of the weaker party — tenant, employee, client — and stay silent on ordinary, fair terms
(an inspection with notice, a governing-law clause): a flood of warnings is as useless as none.

Optionally the LLM may suggest more risks for important clauses the checklist didn't flag. Those are
marked source = "llm" (shown as AI-suggested), must be at least "medium", and are dropped if they state
a number that isn't in the clause.

This is not legal advice; the recommendations say when to ask a lawyer.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from decimal import Decimal

from app.analysis.facts import MONEY, NUMBER_IN, notice_days_in, parse_amount, parse_duration, sentences, to_days
from app.analysis.types import ClauseResult, ContractFacts, RiskResult
from app.models.enums import ClauseType, ContractType, RiskCategory, RiskLevel

logger = logging.getLogger(__name__)
ORDER = [RiskLevel.LOW, RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL]


def bump(level: RiskLevel, steps: int = 1) -> RiskLevel:
    return ORDER[min(len(ORDER) - 1, ORDER.index(level) + steps)]


def months_in(text: str) -> int | None:
    """The first duration in the text, in months (24 months → 24, 2 years → 24, 90 days → 3)."""
    span = parse_duration(text)
    return round(to_days(*span) / 30) if span else None


def first_sentence_with(text: str, pattern: str) -> str:
    for s in sentences(text):  # facts.sentences: doesn't cut "Rs. 500" after "Rs."
        if re.search(pattern, s, re.I):
            return s.strip()
    return text.strip()[:200]


Check = Callable[[ClauseResult, ContractFacts], RiskResult | None]


def _risk(key: str, clause: ClauseResult, title: str, category: RiskCategory, severity: RiskLevel, explanation: str,
          recommendation: str) -> RiskResult:
    return RiskResult(key=key, title=title, category=category, severity=severity, explanation=explanation, page=clause.page_start,
                      clause_title=clause.title, recommendation=recommendation)


# ---------- the checks ----------


PROHIBITION = re.compile(r"\b(may not|cannot|can not|shall not|will not|is not allowed to)\s+(?:be\s+)?terminat|"
                         r"no party may terminate|neither party may terminate|not be terminated", re.I)


def lock_in(clause: ClauseResult, _: ContractFacts) -> RiskResult | None:
    """A real lock-in PROHIBITS ending the contract for a time. "After the lock-in period, either party may terminate with
    two months' notice" is not one (found in 6.4: it was reported as a 2-month lock-in)."""
    sentence = next((x for x in sentences(clause.text) if PROHIBITION.search(x)), None)
    if sentence is None:
        return None
    months = months_in(sentence)
    severity = RiskLevel.MEDIUM if (months or 0) <= 6 else RiskLevel.HIGH  # longer than 6 months: high
    penalty = re.search(r"remaining|deducted|forfeit|liable to pay|shall pay the rent", clause.text, re.I)
    period = f"{months} months" if months else "a lock-in period"
    return _risk("lock_in", clause, f"Lock-in of {period}", RiskCategory.TERMINATION, severity,
                 f"You can't end the agreement during {'the first ' + period if months else 'the lock-in period'}"
                 + (", and leaving early costs you the rest of that period's payments." if penalty else "."),
                 "Only sign if you're sure you'll stay that long, or ask for a shorter lock-in or an exit fee instead.")


def per_day_late_fee(clause: ClauseResult, _: ContractFacts) -> RiskResult | None:
    sentence = first_sentence_with(clause.text, r"(for each|per|every) day")
    if not (re.search(r"(for each|per|every) day", sentence, re.I) and re.search(r"late|delay|overdue|after the", sentence, re.I)
            and MONEY.search(sentence)):
        return None
    fee = MONEY.search(sentence).group(0)
    return _risk("per_day_late_fee", clause, f"Late fee of {fee} for every day", RiskCategory.FINANCIAL, RiskLevel.MEDIUM,
                 f"A late payment costs {fee} for each day of delay, so a two-week delay already costs 14 times that.",
                 "Pay on time (set a reminder), or ask for a one-time late fee or a cap on the total.")


def late_interest(clause: ClauseResult, _: ContractFacts) -> RiskResult | None:
    rate = r"interest (?:at|of)?\s*(?:the rate of\s*)?(\d+(?:\.\d+)?)\s*%\s*(?:\([^)]*\)\s*)?(?:per|a|each|every)\s*month"
    m = re.search(rate, clause.text, re.I)
    if not m:
        return None
    monthly = Decimal(m.group(1))
    yearly = monthly * 12
    severity = RiskLevel.MEDIUM if monthly >= 2 else RiskLevel.LOW
    return _risk("late_interest", clause, f"Late-payment interest of {m.group(1)}% a month ({yearly.normalize()}% a year)",
                 RiskCategory.FINANCIAL, severity, f"Overdue amounts grow by {m.group(1)}% every month — {yearly.normalize()}% a year.",
                 "Pay on time; if you expect delays, ask for a lower rate or a grace period.")


def fixed_exit_charge(clause: ClauseResult, _: ContractFacts) -> RiskResult | None:
    sentence = first_sentence_with(clause.text, r"regardless|irrespective|fixed charge")
    if not (re.search(r"regardless of|irrespective of|fixed charge|in any case", sentence, re.I)
            and re.search(r"vacat|exit|leav|move out|end of the (term|tenancy)|hand(ing)? over", sentence, re.I)
            and MONEY.search(sentence)):
        return None
    fee = MONEY.search(sentence).group(0)
    return _risk("fixed_exit_charge", clause, f"Fixed exit charge of {fee}", RiskCategory.FINANCIAL, RiskLevel.MEDIUM,
                 f"You pay {fee} when you leave even if nothing needs fixing — it is not tied to actual damage.",
                 "Ask to pay only for actual damage beyond normal wear and tear, backed by photos at move-in and move-out.")


def non_compete(clause: ClauseResult, _: ContractFacts) -> RiskResult | None:
    if clause.clause_type != ClauseType.NON_COMPETE and not re.search(r"shall not (work for|join|engage).{0,60}compet", clause.text, re.I):
        return None
    months = months_in(clause.text)
    broad = re.search(r"\bany (role|capacity|company|business)\b|anywhere|in india|worldwide", clause.text, re.I)
    severity = RiskLevel.HIGH if (months or 0) > 12 or broad else RiskLevel.MEDIUM
    span = f"{months} months" if months else "a period"
    return _risk("non_compete", clause, f"Non-compete for {span} after you leave", RiskCategory.LEGAL, severity,
                 f"You may not work for a competitor for {span} after leaving" + (", in a very broad area and role." if broad else ".")
                 + " Post-employment non-competes are often not enforceable in India (Section 27, Indian Contract Act), but they "
                   "can still lead to disputes.",
                 "Ask to narrow it (shorter, specific competitors, your role only) and check with a lawyer before relying on it.")


def training_bond(clause: ClauseResult, facts: ContractFacts) -> RiskResult | None:
    if not (re.search(r"repay|pay back|refund", clause.text, re.I) and re.search(r"leave|resign|exit|quit", clause.text, re.I)
            and re.search(r"within|before", clause.text, re.I) and MONEY.search(clause.text)):
        return None
    amount = parse_amount(clause.text)
    share = amount / facts.contract_value if amount and facts.contract_value else None
    severity = RiskLevel.HIGH if share is not None and share >= Decimal("0.15") else RiskLevel.MEDIUM
    months = months_in(clause.text)
    return _risk("training_bond", clause, f"Repay {MONEY.search(clause.text).group(0)} if you leave early", RiskCategory.FINANCIAL,
                 severity, f"Leaving {'within ' + str(months) + ' months' if months else 'early'} costs you "
                           f"{MONEY.search(clause.text).group(0)}" + (f" — about {int(share * 12)} months of pay." if share else "."),
                 "Ask for the amount to reduce each month you stay, and for actual training costs to be shown.")


def auto_renewal(clause: ClauseResult, facts: ContractFacts) -> RiskResult | None:
    from app.analysis.facts import AUTO_NO, AUTO_YES

    if AUTO_NO.search(clause.text) or not AUTO_YES.search(clause.text):
        return None
    days = notice_days_in(clause.text)  # the notice to STOP the renewal, from this clause — not the contract's termination notice
    severity = RiskLevel.MEDIUM if days is None or days >= 30 else RiskLevel.LOW
    increase = re.search(r"(\d+(?:\.\d+)?)\s*%", clause.text)
    if increase:
        severity = bump(severity)
    return _risk("auto_renewal", clause, "Renews automatically" + (f" with a {increase.group(1)}% increase" if increase else ""),
                 RiskCategory.FINANCIAL, severity,
                 "It renews by itself unless you give notice in time" + (f" ({days} days before the end)" if days else "")
                 + "; miss the date and you're committed to another term.",
                 "ClauseWise sets a reminder before the notice deadline. Decide early whether you want to renew.")


def liability_cap(clause: ClauseResult, facts: ContractFacts) -> RiskResult | None:
    if clause.clause_type != ClauseType.LIABILITY:
        return None
    m = re.search(r"(?:limited to|shall not exceed|not exceed|capped at) (?:the )?(?:total |aggregate )?(?:fees|amounts?|charges) "
                  r"paid[^.]{0,40}?(\w+ \(\d+\)|\d+|[a-z]+) months?", clause.text, re.I)
    if m:
        months = months_in(m.group(1) + " months")
        if months is not None and months <= 6:
            return _risk("liability_cap", clause, f"Liability capped at {months} months of fees", RiskCategory.LIABILITY,
                         RiskLevel.HIGH if months <= 1 else RiskLevel.MEDIUM,
                         f"If the other side causes a loss, you can recover at most the fees of {months} months — often far "
                         f"less than the damage.", "Ask for a higher cap (e.g. 12 months of fees) and no cap for data loss or fraud.")
    return None


def personal_guarantee(clause: ClauseResult, _: ContractFacts) -> RiskResult | None:
    if not re.search(r"personal(ly)? (guarantee|liable)|guarantor", clause.text, re.I):
        return None
    unlimited = re.search(r"unconditional|all amounts|unlimited|jointly and severally", clause.text, re.I)
    return _risk("personal_guarantee", clause, "You are personally liable" + (" without limit" if unlimited else ""),
                 RiskCategory.FINANCIAL, RiskLevel.HIGH if unlimited else RiskLevel.MEDIUM,
                 "Your own savings and property can be used to pay this debt, not just the business's.",
                 "Ask for a cap on the guarantee or for it to end once part of the loan is repaid.")


def one_sided_indemnity(clause: ClauseResult, _: ContractFacts) -> RiskResult | None:
    if clause.clause_type != ClauseType.INDEMNITY or re.search(r"each party|mutual|both parties|either party", clause.text, re.I):
        return None
    # Name the sides when the clause does (found in 6.7: given "only one side has to cover the other's losses", llama3 wrote
    # "only the provider has to cover the client's losses" in two summaries — the clause says the Client indemnifies the Provider).
    who = re.search(r"\b(?:the\s+)?([A-Z][\w-]+)\s+shall\s+indemnify(?:\s+and\s+hold\s+harmless)?\s+(?:the\s+)?([A-Z][\w-]+)", clause.text)
    explanation = (f"Only the {who[1]} has to cover the {who[2]}'s losses and legal costs, not the other way round." if who
                   else "Only one side has to cover the other's losses and legal costs.")
    return _risk("one_sided_indemnity", clause, "One-sided indemnity", RiskCategory.LEGAL, RiskLevel.MEDIUM,
                 explanation, "Ask for the indemnity to apply to both sides.")


def data_outside_india(clause: ClauseResult, _: ContractFacts) -> RiskResult | None:
    if not re.search(r"(stor|process|host|transfer)\w*[^.]{0,60}outside india|outside india[^.]{0,40}(data|processors?)",
                     clause.text, re.I):
        return None
    return _risk("data_outside_india", clause, "Your data may leave India", RiskCategory.PRIVACY, RiskLevel.MEDIUM,
                 "Data may be stored or processed abroad, which matters for privacy rules and customer promises.",
                 "Ask where data is kept, and for India-only storage if your customers or the law require it.")


def long_notice(clause: ClauseResult, facts: ContractFacts) -> RiskResult | None:
    if clause.clause_type != ClauseType.TERMINATION or "NOTICE" not in clause.title.upper() or not facts.notice_period_days:
        return None
    if facts.notice_period_days < 90:
        return None
    return _risk("long_notice", clause, f"{facts.notice_period_days}-day notice period", RiskCategory.TERMINATION, RiskLevel.LOW,
                 f"You must give {facts.notice_period_days} days' notice to leave, which can delay a new job.",
                 "Ask whether the notice can be shortened or bought out, and plan ahead.")


def price_increase(clause: ClauseResult, _: ContractFacts) -> RiskResult | None:
    sentence = first_sentence_with(clause.text, r"increase|escalat|revis")
    m = re.search(r"(increase|escalat\w*|revis\w*)[^.]{0,50}?(\d+(?:\.\d+)?)\s*%", sentence, re.I)
    if not m or not re.search(r"increase|escalat|revis", sentence, re.I):
        return None
    rate = Decimal(m.group(2))
    return _risk("price_increase", clause, f"Price can go up by {m.group(2)}%", RiskCategory.FINANCIAL,
                 RiskLevel.MEDIUM if rate > 10 else RiskLevel.LOW, f"The amount you pay can rise by {m.group(2)}%.",
                 "Budget for the increase, and ask for a cap or for it to apply only on renewal.")


def floating_rate(clause: ClauseResult, _: ContractFacts) -> RiskResult | None:
    if not re.search(r"floating|variable (rate|interest)|linked to (the )?(mclr|repo|eblr|rllr|benchmark)", clause.text, re.I):
        return None
    return _risk("floating_rate", clause, "Floating interest rate", RiskCategory.FINANCIAL, RiskLevel.LOW,
                 "The interest rate can change during the loan, so your payments can go up.",
                 "Ask how often it can change and whether you can switch to a fixed rate or prepay without charges.")


def non_solicitation(clause: ClauseResult, _: ContractFacts) -> RiskResult | None:
    if clause.clause_type != ClauseType.NON_SOLICITATION and not re.search(r"shall not (solicit|hire|employ|poach)", clause.text, re.I):
        return None
    months = months_in(clause.text)
    return _risk("non_solicitation", clause, "Hiring restriction" + (f" for {months} months" if months else ""), RiskCategory.OPERATIONAL,
                 RiskLevel.MEDIUM if (months or 12) >= 12 else RiskLevel.LOW,
                 "You may not hire (or approach) the other side's staff or clients" + (f" for {months} months." if months else "."),
                 "Check it doesn't block normal hiring, e.g. people who apply on their own, and ask for a shorter period.")


CHECKS: list[tuple[set[ClauseType] | None, Check]] = [
    ({ClauseType.TERMINATION}, lock_in),
    ({ClauseType.PAYMENT, ClauseType.MAINTENANCE}, per_day_late_fee),
    (None, late_interest),
    ({ClauseType.MAINTENANCE, ClauseType.PAYMENT}, fixed_exit_charge),
    ({ClauseType.NON_COMPETE, ClauseType.OTHER}, non_compete),
    ({ClauseType.PAYMENT, ClauseType.TERMINATION, ClauseType.OTHER}, training_bond),
    ({ClauseType.RENEWAL}, auto_renewal),
    ({ClauseType.LIABILITY}, liability_cap),
    ({ClauseType.LIABILITY, ClauseType.PAYMENT, ClauseType.OTHER}, personal_guarantee),
    ({ClauseType.INDEMNITY}, one_sided_indemnity),
    ({ClauseType.CONFIDENTIALITY, ClauseType.OTHER, ClauseType.WARRANTY}, data_outside_india),
    ({ClauseType.TERMINATION}, long_notice),
    ({ClauseType.PAYMENT, ClauseType.RENEWAL}, price_increase),
    ({ClauseType.PAYMENT, ClauseType.OTHER}, floating_rate),
    ({ClauseType.NON_SOLICITATION, ClauseType.CONFIDENTIALITY}, non_solicitation),
]


def check_risks(clauses: list[ClauseResult], contract: ContractFacts) -> list[RiskResult]:
    risks: list[RiskResult] = []
    for clause in clauses:
        for types, check in CHECKS:
            if types is not None and clause.clause_type not in types:
                continue
            if (risk := check(clause, contract)) and not any(r.key == risk.key and r.clause_title == risk.clause_title for r in risks):
                risks.append(risk)
    return risks


# ---------- score ----------

WEIGHT = {RiskLevel.LOW: 0.10, RiskLevel.MEDIUM: 0.25, RiskLevel.HIGH: 0.45, RiskLevel.CRITICAL: 0.70}


def risk_score(risks: list[RiskResult]) -> tuple[int, RiskLevel]:
    """0–100. Each risk removes a share of what's left: 1 − Π(1 − weight). Three medium risks → 58."""
    remaining = 1.0
    for r in risks:
        remaining *= 1 - WEIGHT[r.severity]
    score = round(100 * (1 - remaining))
    level = RiskLevel.LOW if score < 25 else RiskLevel.MEDIUM if score < 50 else RiskLevel.HIGH if score < 75 else RiskLevel.CRITICAL
    return score, level


# ---------- AI-suggested (optional) ----------

AI_TYPES = {ClauseType.TERMINATION, ClauseType.PAYMENT, ClauseType.LIABILITY, ClauseType.INDEMNITY, ClauseType.RENEWAL,
            ClauseType.SECURITY_DEPOSIT, ClauseType.INTELLECTUAL_PROPERTY, ClauseType.NON_SOLICITATION}
AI_PROMPT = ("You review ONE clause of a contract for the person who signs it ({party}). Say whether it is unusually risky or "
             "one-sided for them compared with a fair, standard contract. Ordinary, balanced terms are NOT risky. Use only the "
             "clause text; quote numbers exactly.")
AI_SCHEMA = {"type": "object", "properties": {
    "risky": {"type": "boolean"}, "severity": {"type": "string", "enum": ["low", "medium", "high"]},
    "category": {"type": "string", "enum": [c.value for c in RiskCategory]}, "title": {"type": "string"},
    "explanation": {"type": "string"}, "recommendation": {"type": "string"}},
    "required": ["risky", "severity", "category", "title", "explanation", "recommendation"]}
PARTY = {ContractType.RENTAL: "the tenant", ContractType.EMPLOYMENT: "the employee", ContractType.SERVICE: "the client",
         ContractType.FREELANCE: "the freelancer", ContractType.LOAN: "the borrower", ContractType.NDA: "either party"}


def ai_risks(llm, clauses: list[ClauseResult], already: list[RiskResult], contract_type: ContractType | None) -> list[RiskResult]:
    flagged = {r.clause_title for r in already}
    out = []
    for clause in clauses:
        if clause.clause_type not in AI_TYPES or clause.title in flagged:
            continue
        try:
            reply = json.loads(llm.generate(AI_PROMPT.format(party=PARTY.get(contract_type, "the person signing")),
                                            [{"role": "user", "content": f"{clause.title}\n{clause.text[:2000]}"}], json_schema=AI_SCHEMA))
        except Exception as exc:
            logger.warning("AI risk check failed for %r: %s", clause.title, exc)
            continue
        if not reply.get("risky") or reply.get("severity") == "low":
            continue
        said = " ".join(str(reply.get(k, "")) for k in ("title", "explanation"))  # claims about the clause; a recommendation may
        # propose new numbers ("ask for 30 days"), so it isn't checked
        if any(n not in clause.text for n in NUMBER_IN.findall(said)):
            logger.info("Dropped an AI-suggested risk on %r: it states a number that isn't in the clause", clause.title)
            continue
        out.append(RiskResult(key="ai", title=reply["title"][:255], category=RiskCategory(reply["category"]),
                              severity=RiskLevel(reply["severity"]), explanation=reply["explanation"], page=clause.page_start,
                              clause_title=clause.title, recommendation=reply.get("recommendation"), source="llm"))
    return out
