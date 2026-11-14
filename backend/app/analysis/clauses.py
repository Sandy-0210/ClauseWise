"""
Step 6.2 — split a contract into clauses and say what kind each one is.

Splitting (rules): contracts are written as sections — "7. LOCK-IN PERIOD" followed by its text.
A clause starts at
- a numbered heading in capitals: "7. LOCK-IN PERIOD", "12 GOVERNING LAW";
- a numbered heading run into its text: "12. TERMINATION. Either party may…";
- an unnumbered heading line in capitals: "RENT AND LATE PAYMENT" (the demo contracts' style; the first
  one before any clause is the document's title and is skipped), incl. "ANNEXURE A - PAYMENT SCHEDULE";
and runs until the next one. Numbered sentences inside it ("9.1 The Tenant shall…") stay part of it.
Text before the first clause (the title and the parties) and the signature block ("IN WITNESS
WHEREOF…") are not clauses.

Classifying: the heading usually says what the clause is ("SECURITY DEPOSIT", "NON-COMPETE"), so an
ordered list of heading rules decides first — exact and repeatable. Only a clause whose heading
matches no rule is classified from its text by the LLM (with a JSON schema, so the answer is always
one of the allowed types), and failing that it is "other" with low confidence.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

from app.analysis.types import ClauseResult
from app.models.enums import ClauseType, ContractType, Importance
from app.processing.clean import CleanPage

logger = logging.getLogger(__name__)

NUMBERED = re.compile(r"^(?P<number>\d{1,2}(?:\.\d{1,2})*)\.?\s+(?P<rest>.+)$")
SCHEDULE = re.compile(r"^(ANNEXURE|SCHEDULE|APPENDIX|EXHIBIT)\b", re.I)
SIGNATURES = re.compile(r"^(IN WITNESS WHEREOF|SIGNED BY|EXECUTED BY)\b", re.I)


def is_caps(text: str) -> bool:
    letters = [ch for ch in text if ch.isalpha()]
    return len(letters) >= 3 and sum(ch.isupper() for ch in letters) / len(letters) > 0.8


def heading(line: str) -> tuple[str | None, str, str] | None:
    """A clause heading → (number, title, text on the same line); otherwise None."""
    m = NUMBERED.match(line)
    if m:
        number, rest = m.group("number"), m.group("rest").strip()
        if "." not in number and is_caps(rest) and len(rest) <= 80:  # "7. LOCK-IN PERIOD"
            return number, rest.rstrip(".:"), ""
        inline = re.match(r"^(?P<title>[A-Z][A-Z0-9 ,&/'()-]{2,79})[.:]\s+(?P<text>\S.*)$", rest)  # "12. TERMINATION. Either…"
        if "." not in number and inline and is_caps(inline.group("title")):
            return number, inline.group("title").strip(), inline.group("text")
        return None  # "9.1 The Tenant shall…" — a numbered sentence inside a clause
    if SCHEDULE.match(line) and is_caps(line) and len(line) <= 100:
        return None, line.strip(), ""
    if is_caps(line) and len(line) <= 80 and not line.rstrip().endswith((".", ",", ";")) and len(re.findall(r"[A-Za-z]{2,}", line)) >= 1:
        return None, line.strip().rstrip(":"), ""  # an unnumbered heading in capitals: "RENT AND LATE PAYMENT"
    return None


@dataclass
class _Open:
    number: str | None
    title: str
    lines: list[str]
    page_start: int
    page_end: int


def split_clauses(pages: list[CleanPage]) -> list[ClauseResult]:
    clauses: list[ClauseResult] = []
    current: _Open | None = None

    def close() -> None:
        if current is not None:
            clauses.append(ClauseResult(title=current.title, clause_type=ClauseType.OTHER, text="\n".join(current.lines).strip(),
                                        page_start=current.page_start, page_end=current.page_end, number=current.number))

    title_seen = False  # the first unnumbered capitals line before any clause is the document's title
    for page in pages:
        for line in (l.strip() for l in page.text.split("\n")):  # noqa: E741
            if not line:
                continue
            found = heading(line)
            if found and found[0] is None and not clauses and current is None and not title_seen and not SCHEDULE.match(line):
                title_seen = True  # "RESIDENTIAL RENTAL AGREEMENT", "OFFICE LEASE — INDIRANAGAR STUDIO"
                continue
            if found:
                close()
                number, title, text = found
                current = _Open(number, title, [text] if text else [], page.page_number, page.page_number)
            elif SIGNATURES.match(line):
                close()
                current = None  # the signature block is not a clause
            elif current is not None:
                current.lines.append(line)
                current.page_end = page.page_number
    close()
    return clauses


# ---------- classification ----------

# Ordered: the first rule whose words appear in the heading wins ("TERM AND RENEWAL" → renewal,
# because renewal is checked before the bare word TERM). \b keeps "TERM" from matching "TERMINATION".
HEADING_RULES: list[tuple[ClauseType, str]] = [
    (ClauseType.NON_COMPETE, r"NON[- ]?COMPET|RESTRICTIVE COVENANT|COMPETING"),
    (ClauseType.NON_SOLICITATION, r"NON[- ]?SOLICIT|SOLICITATION"),
    (ClauseType.FORCE_MAJEURE, r"FORCE MAJEURE"),
    (ClauseType.INDEMNITY, r"INDEMN"),
    (ClauseType.INTELLECTUAL_PROPERTY, r"INTELLECTUAL PROPERTY|\bIPR?\b|OWNERSHIP|WORK PRODUCT|TRADE ?MARK|COPYRIGHT|\bLICEN[CS]E|PATENT"),
    (ClauseType.CONFIDENTIALITY, r"CONFIDENTIAL|NON[- ]?DISCLOSURE"),
    (ClauseType.SECURITY_DEPOSIT, r"\bDEPOSIT"),
    (ClauseType.GOVERNING_LAW, r"GOVERNING LAW|APPLICABLE LAW|JURISDICTION"),
    (ClauseType.DISPUTE_RESOLUTION, r"DISPUTE|ARBITRATION|MEDIATION"),
    (ClauseType.LIABILITY, r"LIABILIT|REMEDIES|DAMAGES|GUARANTOR|PERSONAL GUARANTEE"),
    (ClauseType.WARRANTY, r"WARRANT|SERVICE LEVEL|\bSLA\b|GUARANTEE"),
    (ClauseType.ASSIGNMENT, r"ASSIGNMENT|SUB-?LET|TRANSFER OF"),
    (ClauseType.RENEWAL, r"RENEW"),
    (ClauseType.TERMINATION, r"TERMINAT|NOTICE PERIOD|LOCK-?IN|PROBATION|RESIGN|SEPARATION|EXIT CLAUSE"),
    (ClauseType.MAINTENANCE, r"MAINTENANCE|REPAIR|UTILIT|PAINT"),
    (ClauseType.PAYMENT, r"\bRENT\b|\bFEES?\b|PAYMENT|COMPENSATION|SALARY|REMUNERATION|CHARGES|\bPRICE|INVOIC|\bBOND\b|"
                         r"CONSIDERATION|STIPEND|INTEREST"),
    # Ordinary headings that are known to be "other": no need to ask the LLM.
    (ClauseType.OTHER, r"\bTERM\b|DURATION|USE OF|INSPECTION|\bSERVICES\b|SCOPE|START DATE|PLACE OF WORK|WORKING HOURS|\bLEAVE\b|"
                       r"DEFINITIONS|INTERPRETATION|NOTICES|ENTIRE AGREEMENT|AMENDMENT|SEVERABILITY|COUNTERPARTS|GENERAL"),
]
# Headings whose meaning depends on the kind of contract.
CONTEXT_RULES: dict[ContractType, list[tuple[ClauseType, str]]] = {
    ContractType.NDA: [(ClauseType.CONFIDENTIALITY, r"OBLIGATIONS|EXCLUSIONS|RETURN OF|INFORMATION|PERMITTED")],
}
IMPORTANCE = {
    ClauseType.TERMINATION: Importance.HIGH, ClauseType.PAYMENT: Importance.HIGH, ClauseType.NON_COMPETE: Importance.HIGH,
    ClauseType.LIABILITY: Importance.HIGH, ClauseType.INDEMNITY: Importance.HIGH, ClauseType.RENEWAL: Importance.HIGH,
    ClauseType.SECURITY_DEPOSIT: Importance.HIGH, ClauseType.GOVERNING_LAW: Importance.LOW, ClauseType.OTHER: Importance.LOW,
}
TYPE_DESCRIPTIONS = {
    "termination": "ending the contract, notice periods, lock-in, probation", "payment": "money to be paid: rent, fees, salary, charges",
    "confidentiality": "keeping information secret", "indemnity": "one party covering the other's losses",
    "liability": "limits on who pays for damage", "non_compete": "not working for or starting a competitor",
    "non_solicitation": "not hiring or poaching staff or clients", "renewal": "extending the contract",
    "governing_law": "which country's law and courts", "dispute_resolution": "arbitration or how disputes are settled",
    "intellectual_property": "who owns work and ideas", "force_majeure": "events outside anyone's control",
    "warranty": "promises about quality or service levels", "assignment": "transferring the contract to someone else",
    "security_deposit": "a refundable deposit", "maintenance": "repairs, upkeep, utilities", "other": "anything else",
}
CLASSIFY_PROMPT = ("You classify one clause of a contract. Pick the single clause type that best describes what the clause is "
                   "about. Types: " + "; ".join(f"{k} = {v}" for k, v in TYPE_DESCRIPTIONS.items()) + ". Use only the clause text.")
CLASSIFY_SCHEMA = {"type": "object", "properties": {"clause_type": {"type": "string", "enum": [t.value for t in ClauseType]}},
                   "required": ["clause_type"]}


def type_from_heading(title: str, contract_type: ContractType | None = None) -> ClauseType | None:
    upper = title.upper()
    for clause_type, pattern in [*CONTEXT_RULES.get(contract_type, []), *HEADING_RULES]:
        if re.search(pattern, upper):
            return clause_type
    return None


def type_from_llm(llm, title: str, text: str) -> ClauseType | None:
    try:
        reply = llm.generate(CLASSIFY_PROMPT, [{"role": "user", "content": f"{title}\n{text[:1500]}"}], json_schema=CLASSIFY_SCHEMA)
        return ClauseType(json.loads(reply)["clause_type"])
    except Exception as exc:  # no model, a timeout, or a reply that isn't the schema: fall back to "other"
        logger.warning("Could not classify clause %r with the LLM: %s", title, exc)
        return None


def classify(clauses: list[ClauseResult], contract_type: ContractType | None = None, llm=None) -> list[ClauseResult]:
    for clause in clauses:
        found = type_from_heading(clause.title, contract_type)
        if found is not None:
            clause.clause_type, clause.confidence, clause.method = found, 0.95, "rule"
        elif llm is not None and (guess := type_from_llm(llm, clause.title, clause.text)) is not None:
            clause.clause_type, clause.confidence, clause.method = guess, 0.6, "llm"
        else:
            clause.clause_type, clause.confidence, clause.method = ClauseType.OTHER, 0.4 if llm is None else 0.3, "rule"
        clause.importance = IMPORTANCE.get(clause.clause_type, Importance.MEDIUM)
    return clauses
