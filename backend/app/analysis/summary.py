"""
Step 6.5 — plain English: the contract's summary and short explanations of its clauses.

The LLM writes the words; the RULES supply the facts. The prompt hands it the extracted facts
(parties, dates, money, notice, risks) and the clauses, and every number in what it writes must be
in the contract or in those facts — otherwise its text is thrown away. A summary built from the facts
alone (`template_summary`) is used when no model is running or its text fails the check, so a
contract always gets a correct, if plainer, summary.

Clause explanations are written for the clauses that matter most (those with a risk, then the
important ones) — up to EXPLAIN_LIMIT per contract, so analysis stays around a minute on a laptop;
the rest can be explained on request (step 6.6).
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable

from app.analysis.facts import NUMBER_IN
from app.analysis.types import AnalysisResult, ClauseResult
from app.models.enums import ContractType, EntityType, Importance, PaymentFrequency
from app.processing.clean import ends_sentence

logger = logging.getLogger(__name__)
EXPLAIN_LIMIT = 8

SUMMARY_PROMPT = ("You explain a contract to the person who signs it, in simple English. Use ONLY the facts and clauses given. "
                  "Write an executive summary of 2–3 sentences (who, what, how long, the money), then 3–6 bullet points of at "
                  "most 25 words each with what matters most, including the risks. Quote amounts, dates and periods exactly as "
                  "given, and describe each amount as the contract does: what it is for, who pays whom and when. Keep exactly who must "
                  "do what. No legal advice.")
# 6.7 hand review: a training-bond repayment was called a "joining fee", and "major repairs are paid by the Landlord" became
# "the tenant's responsibility" — numbers right, meaning wrong, so the prompt now insists on who pays and who does what.
# Length limits are enforced while generating: in 6.5 llama3 wrote one endless bullet, hit the token limit mid-string and
# the JSON was cut off ("Unterminated string").
SUMMARY_SCHEMA = {"type": "object", "properties": {
    "executive_summary": {"type": "string", "maxLength": 600},
    "detailed_summary": {"type": "array", "items": {"type": "string", "maxLength": 300}, "minItems": 1, "maxItems": 6}},
    "required": ["executive_summary", "detailed_summary"]}
# Rules from the 6.7 hand review of 35 explanations: llama3 swapped who notifies whom ("you must tell the landlord before
# they inspect"), dropped "either party" and "renews automatically", called a money cap a "timeframe", and added a computed
# number ("12 monthly payments") that the number check then rejected. Writing to "you" made it guess which party the reader
# is ("if you're the tenant…"), and role examples in the prompt leaked ("As the tenant, you will work 9:30 to 6:30"), so it
# now writes in the third person with the clause's own names. Asked for names, it then invented "{Party A}" and
# "(e.g. Company X)" when a clause names none — hence "a party" / "the other party".
EXPLAIN_PROMPT = ("Explain this contract clause in ONE or TWO short, simple sentences: what it means in practice. Use only the "
                  "clause text and add nothing that isn't in it. Write in the third person and call the parties by the names the "
                  "clause uses; if it names none, say \"a party\" or \"the other party\" — never invent names, placeholders or "
                  "examples. Keep exactly who must do what, who pays whom and who notifies whom. Keep every condition that "
                  "changes the outcome, such as automatic renewal, exceptions, deadlines and limits. A limit on liability is a "
                  "maximum amount of money. Quote numbers exactly and do not calculate new ones. No legal advice.")
EXPLAIN_SCHEMA = {"type": "object", "properties": {"plain_english": {"type": "string", "maxLength": 500}}, "required": ["plain_english"]}

KIND = {"rental": "Rental agreement", "employment": "Employment offer", "service": "Service agreement",
        "nda": "Non-disclosure agreement", "freelance": "Freelance agreement", "loan": "Loan agreement",
        "partnership": "Partnership agreement", "other": "Contract"}
FREQUENCY_WORDS = {PaymentFrequency.MONTHLY: "a month", PaymentFrequency.YEARLY: "a year", PaymentFrequency.QUARTERLY: "a quarter",
                   PaymentFrequency.HALF_YEARLY: "every six months", PaymentFrequency.ONE_TIME: "once",
                   PaymentFrequency.MILESTONE: "per milestone", PaymentFrequency.OTHER: ""}


def rupees(amount) -> str:
    """150000 → 'Rs. 1,50,000' (Indian grouping: the last 3 digits, then pairs)."""
    digits = str(int(amount))
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return "Rs. " + ",".join([g for g in [head, *groups] if g] + [tail])


def day(d) -> str:
    return f"{d.day} {d.strftime('%B %Y')}"


# Numbers written as words count too (found in 6.7: llama3 turned "two (2) consecutive months" into "three months straight",
# which a digits-only check can't see). "one" is left out: it is mostly not a number ("no one", "one of").
NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero . two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen "
    "nineteen twenty".split()) if w != "."}
NUMBER_WORDS |= {"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90"}
TENS = "twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety"
UNITS = "one|two|three|four|five|six|seven|eight|nine"
COMPOUND = re.compile(rf"\b({TENS})[- ]({UNITS})\b", re.IGNORECASE)  # "twenty-four" is 24, not 20 and 4
WORD_NUMBER = re.compile(r"\b(" + "|".join(NUMBER_WORDS) + r")\b", re.IGNORECASE)


def digits(text: str) -> set[str]:
    unit = {w: i + 1 for i, w in enumerate(UNITS.split("|"))}
    text = COMPOUND.sub(lambda m: str(int(NUMBER_WORDS[m[1].lower()]) + unit[m[2].lower()]), text)
    return {n.replace(",", "") for n in NUMBER_IN.findall(text)} | {NUMBER_WORDS[w.lower()] for w in WORD_NUMBER.findall(text)}


def numbers_supported(text: str, *sources: str) -> bool:
    """Every number written — in digits or words — must be in a source (commas ignored: 1,50,000 = 150000)."""
    allowed = set().union(*(digits(s) for s in sources))
    return digits(text) <= allowed


# ---------- facts as text ----------


def facts_digest(result: AnalysisResult, contract_type: ContractType | None) -> str:
    c = result.contract
    parties = [f.raw_value for f in result.facts if f.entity_type == EntityType.PARTY]
    deposit = next((f.raw_value for f in result.facts if f.entity_type == EntityType.SECURITY_DEPOSIT), None)
    lines = [f"Kind of contract: {KIND.get(contract_type, 'Contract') if contract_type else 'Contract'}"]
    if parties:
        lines.append("Parties: " + " and ".join(parties))
    if c.effective_date:
        lines.append(f"Starts: {day(c.effective_date)}")
    if c.expiry_date:
        lines.append(f"Ends: {day(c.expiry_date)}")
    if c.notice_period_days:
        lines.append(f"Notice period: {c.notice_period_days} days")
    if c.auto_renewal is not None:
        lines.append("Renews automatically: " + ("yes" if c.auto_renewal else "no"))
    if deposit:
        lines.append(f"Security deposit: {deposit}")
    for p in result.payments:
        lines.append(f"Payment: {p.description} — {rupees(p.amount)} {FREQUENCY_WORDS[p.frequency]}".rstrip())
    if c.governing_law:
        lines.append(f"Governing law: {c.governing_law}")
    for r in result.risks:
        lines.append(f"Risk ({r.severity.value}): {r.title} — {r.explanation}")
    if not result.risks:
        lines.append("Risks: none found by the checklist")
    return "\n".join(lines)


def template_summary(result: AnalysisResult, contract_type: ContractType | None) -> tuple[str, list[str]]:
    """A correct summary from the facts alone (no LLM)."""
    c = result.contract
    kind = KIND.get(contract_type, "Contract") if contract_type else "Contract"
    parties = [f.raw_value for f in result.facts if f.entity_type == EntityType.PARTY]
    first = kind + (f" between {' and '.join(parties[:2])}" if parties else "")
    if c.effective_date and c.expiry_date:
        first += f", from {day(c.effective_date)} to {day(c.expiry_date)}"
    elif c.effective_date:
        first += f", starting {day(c.effective_date)}"
    sentences_ = [first + "."]
    money = [f"{p.description} {rupees(p.amount)} {FREQUENCY_WORDS[p.frequency]}".strip() for p in result.payments[:3]]
    if money:
        sentences_.append("Payments: " + "; ".join(money) + ".")
    if result.risks:
        sentences_.append(f"{len(result.risks)} risk{'s' if len(result.risks) != 1 else ''} found: "
                          + "; ".join(r.title for r in result.risks[:3]) + ".")
    else:
        sentences_.append("The checklist found no red flags.")
    bullets = []
    if c.notice_period_days:
        bullets.append(f"Notice period: {c.notice_period_days} days.")
    if c.auto_renewal is not None:
        bullets.append("It renews automatically unless notice is given in time." if c.auto_renewal else "It does not renew automatically.")
    bullets += [f"{r.title}: {r.explanation}" for r in result.risks[:4]]
    return " ".join(sentences_), bullets[:6] or ["No dates, payments or risks were found in the text."]


# ---------- the LLM ----------


def tidy_bullets(raw: list[str], summary: str) -> list[str]:
    """Small models format freely (found in 6.5): leading "•", one huge bullet, a stray "risks_to_consider:" key, or a bullet that
    just repeats the summary. → Clean, sentence-sized points, at most 6."""
    out: list[str] = []
    for item in raw:
        text = re.sub(r"^\s*[•*\-–]+\s*", "", str(item)).strip()
        # a label copied from the FACTS lines, e.g. "… the notice date. (Risk: medium)" (found in 6.7)
        text = re.sub(r"\s*\((?:Risk|Payment|Service Level)[^()]*:[^()]*\)\s*$", "", text).strip()
        if not text or re.fullmatch(r"[\w ]{1,40}:", text) or re.fullmatch(r"\w+_\w+.*", text):
            continue
        if re.sub(r"\W", "", text.lower()) == re.sub(r"\W", "", summary.lower()):
            continue  # a copy of the summary
        if len(text) >= 280 and not ends_sentence(text.rstrip()):  # cut off by the schema's length limit ("… is Rs." isn't an end)
            ends = [m.end() for m in re.finditer(r"[.!?](?=\s|$)", text) if ends_sentence(text[:m.end()])]
            if not ends:
                continue
            text = text[:ends[-1]]
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text) if len(text) > 300 else [text]  # a wall of text → its sentences
        for part in (x.strip() for x in parts):
            if part and part not in out:
                out.append(part)
    return out[:6]



def llm_summary(llm, result: AnalysisResult, contract_type: ContractType | None, source_text: str) -> tuple[str, list[str]] | None:
    digest = facts_digest(result, contract_type)
    clauses = "\n".join(f"- {c.title}: {c.text[:300]}" for c in result.clauses[:30])
    try:
        reply = json.loads(llm.generate(SUMMARY_PROMPT, [{"role": "user", "content": f"FACTS:\n{digest}\n\nCLAUSES:\n{clauses}"}],
                                        json_schema=SUMMARY_SCHEMA))
        summary, bullets = reply["executive_summary"].strip(), tidy_bullets(reply["detailed_summary"], reply["executive_summary"])
    except Exception as exc:
        logger.warning("The LLM summary failed: %s", exc)
        return None
    written = summary + " " + " ".join(bullets)
    if not summary or not numbers_supported(written, source_text, digest):
        logger.info("Dropped the LLM summary: it states a number that is in neither the contract nor its facts")
        return None
    return summary, bullets


def explain(llm, clause: ClauseResult, *, raise_llm_errors: bool = False) -> str | None:
    """`raise_llm_errors`: on request ("explain again") the user must hear that the model is down; in the worker it isn't fatal.

    A text with a number that isn't in the clause gets ONE retry that names the numbers (found in 6.7: llama3 likes to work
    things out — "12 monthly instalments", "Rs. 1,00,000 a month" from a yearly CTC — and at temperature 0 it writes the same
    text every time, so without feedback "explain again" could never succeed). If the retry also fails, nothing is stored."""
    from app.rag.llm import LLMError

    messages = [{"role": "user", "content": f"{clause.title}\n{clause.text[:2000]}"}]
    for attempt in range(2):
        try:
            reply = json.loads(llm.generate(EXPLAIN_PROMPT, messages, json_schema=EXPLAIN_SCHEMA))
            text = generic_parties(re.sub(r"\s+", " ", reply["plain_english"]).strip())
        except LLMError:
            if raise_llm_errors:
                raise
            logger.warning("Could not explain clause %r: the LLM is unavailable", clause.title)
            return None
        except Exception as exc:
            logger.warning("Could not explain clause %r: %s", clause.title, exc)
            return None
        if not text:
            return None
        problem = explanation_problem(text, clause)
        if problem is None:
            return text
        if attempt == 0:
            messages += [{"role": "assistant", "content": json.dumps({"plain_english": text})},
                         {"role": "user", "content": f"{problem} Write the explanation again."}]
    logger.info("Dropped the explanation of %r: %s", clause.title, problem)
    return None


def generic_parties(text: str) -> str:
    """"[Party]" / "{Other Party}" → "a party" / "the other party". Found on the held-out demo contracts in 6.7: for a clause that
    names no one ("either party gives 90 days' notice"), llama3 wrote bracketed placeholders even after being told not to — the
    meaning was right, so the words are fixed rather than the explanation dropped."""
    text = re.sub(r"[\[{]\s*(?:the\s+)?other\s+party\s*[\]}]", "the other party", text, flags=re.IGNORECASE)
    return re.sub(r"[\[{]\s*(?:a\s+|the\s+)?party\s*[\]}]", "a party", text, flags=re.IGNORECASE)


PLACEHOLDER = re.compile(r"[{}\[\]]|\be\.g\.|\bParty [A-Z]\b|\bCompany [A-Z]\b")


def explanation_problem(text: str, clause: ClauseResult) -> str | None:
    """What is wrong with an explanation that a rule can see, said so the model can fix it — or None."""
    extra = digits(text) - digits(clause.title) - digits(clause.text)
    if extra:
        return f"These numbers are not in the clause: {', '.join(sorted(extra))}. Use only numbers that appear in the clause."
    found = PLACEHOLDER.search(text)
    if found and not PLACEHOLDER.search(clause.text):
        return (f"\"{found[0]}\" is a placeholder or example. Use the names the clause uses, or \"a party\" / \"the other "
                "party\".")
    return None


def clauses_to_explain(result: AnalysisResult, limit: int = EXPLAIN_LIMIT) -> list[ClauseResult]:
    risky = {r.clause_title for r in result.risks}
    ranked = sorted(result.clauses, key=lambda c: (c.title not in risky, c.importance != Importance.HIGH,
                                                   c.importance != Importance.MEDIUM))
    return [c for c in ranked if c.title in risky or c.importance != Importance.LOW][:limit]


def summarize(result: AnalysisResult, contract_type: ContractType | None, source_text: str, llm=None,
              keep_alive: Callable[[], object] | None = None) -> AnalysisResult:
    """Fill the summary (LLM if possible, else the template) and explanations of the clauses that matter most.
    `keep_alive` is called between LLM calls (the worker's heartbeat)."""
    written = llm_summary(llm, result, contract_type, source_text) if llm is not None else None
    result.executive_summary, result.detailed_summary = written or template_summary(result, contract_type)
    if llm is not None:
        for clause in clauses_to_explain(result):
            if keep_alive:
                keep_alive()
            clause.plain_english = explain(llm, clause)
    return result
