"""
Step 6.3 — the facts of a contract, by rules: parties, dates, notice period, money, law, payments.

These values drive reminders, the dashboard and risk checks, so they must be EXACT: a wrong deposit
or expiry date is worse than none. Rules give the same answer every time and can be tested; each
fact keeps the words it came from (raw_value) and its page, so the user can check it.

    parse_amount("Rs. 1,50,000")        → 150000        (Indian grouping: lakh = 1,00,000)
    parse_date("29 Sept 2026")          → 2026-09-29
    parse_duration("two (2) months'")   → (2, "month") → 60 days

Where the text doesn't say, the answer is None — never a guess.
"""

from __future__ import annotations

import calendar
import re
from datetime import date
from decimal import Decimal

from app.analysis.types import ClauseResult, ContractFacts, FactResult, PaymentResult
from app.models.enums import ClauseType, EntityType, PaymentFrequency
from app.processing.clean import CleanPage

# ---------- parsers ----------

MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
MONTHS |= {name.lower(): i for i, name in enumerate(calendar.month_abbr) if name} | {"sept": 9}
MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTH_RE})\.?,?\s+(\d{{4}})\b", re.I)
ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
MONEY = re.compile(r"(?:Rs\.?|INR|₹)\s?(\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)(?!\s*%)", re.I)
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "fifteen": 15, "eighteen": 18, "twenty": 20, "twenty-four": 24, "thirty": 30,
         "forty-five": 45, "sixty": 60, "ninety": 90, "a": 1, "an": 1}
UNIT = r"(day|week|month|year)s?"
WORD_RE = "|".join(sorted(WORDS, key=len, reverse=True))
DURATION = re.compile(rf"\b(?:([a-z-]+)\s+\((\d+)\)|(\d+)|({WORD_RE}))\s+(?:calendar\s+)?{UNIT}\b", re.I)
DAYS_PER = {"day": 1, "week": 7, "month": 30, "year": 365}
NUMBER_IN = re.compile(r"\d[\d,.]*\d|\d")  # any number as written, for "is this number in the source?" checks


def parse_amount(text: str) -> Decimal | None:
    m = MONEY.search(text)
    return Decimal(m.group(1).replace(",", "")) if m else None


def parse_date(text: str) -> date | None:
    if m := ISO_DATE.search(text):
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    if m := DATE.search(text):
        try:
            return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
        except ValueError:  # "31 February"
            return None
    return None


def parse_duration(text: str) -> tuple[int, str] | None:
    """'two (2) months'' → (2, 'month'); 'ninety (90) days' → (90, 'day'); '1 year' → (1, 'year')."""
    m = DURATION.search(text)
    if not m:
        return None
    number = m.group(2) or m.group(3)
    value = int(number) if number else WORDS.get(m.group(4).lower())
    return (value, m.group(5).lower()) if value else None


def to_days(amount: int, unit: str) -> int:
    return amount * DAYS_PER[unit]


def add_duration(start: date, amount: int, unit: str) -> date:
    """1 Aug 2026 + 2 years → 1 Aug 2028 (calendar arithmetic, end of month kept in range)."""
    if unit in ("day", "week"):
        return date.fromordinal(start.toordinal() + to_days(amount, unit))
    months = amount * (12 if unit == "year" else 1)
    year, month = divmod(start.month - 1 + months, 12)
    year, month = start.year + year, month + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.;])\s+(?=[A-Z(])|\n", text) if s.strip()]


# ---------- parties ----------

TITLE = r"(?:Mr|Ms|Mrs|Dr|Shri|Smt)\.?\s+"
NAME_RUN = r"[A-Z][\w&.'’-]*(?:\s+(?:[A-Z][\w&.'’-]*|of|and|&))*"


ADDRESS_WORDS = re.compile(r"\b(road|street|st|lane|nagar|avenue|cross|layout|main|floor|apartments?|tower|building|block|"
                           r"sector|colony|marg|chowk|park|view|hill|city|bengaluru|mumbai|pune|delhi|kochi|chennai|hyderabad)\.?$", re.I)


def _clean_name(name: str) -> str | None:
    name = re.sub(rf"^{TITLE}", "", name.strip(" ,.")).strip()
    words = name.split()
    if not 1 <= len(words) <= 8 or re.search(r"\d", name) or name.lower().startswith(("the ", "this ", "each ")):
        return None
    if ADDRESS_WORDS.search(name):  # "Temple Road (the \"Landlord\")": an address, not a party
        return None
    return name


def find_parties(preamble: str) -> list[str]:
    """Names in the opening text: 'between X, … and Y, …', 'X (the "Company")', 'To: Mr. Y,'."""
    found: list[str] = []
    m = re.search(r"\bbetween\s+(.+)", preamble, re.S)
    if m:
        for part in re.split(r",?\s+and\s+(?=" + TITLE + r"|[A-Z])", m.group(1), maxsplit=3)[:2]:
            name = re.match(rf"\s*(?:{TITLE})?({NAME_RUN})", part)
            if name and (clean := _clean_name(name.group(1))):
                found.append(clean)
    if len(found) < 2:  # only if "between X … and Y" didn't name both: X (the "Company")
        for name in re.findall(rf"({NAME_RUN})\s+\((?:the\s+)?[\"“][A-Z][\w ]*[\"”]\)", preamble):
            if (clean := _clean_name(name)) and not any(clean in f or f in clean for f in found):
                found.append(clean)
    for name in re.findall(rf"\bTo:\s*(?:{TITLE})?({NAME_RUN})", preamble):
        if (clean := _clean_name(name)) and clean not in found:
            found.append(clean)
    return found[:4]


# ---------- the facts ----------

START = re.compile(r"\b(?:starts|commences|begins|start|commence|begin|effective)\s+(?:on|from)\s+", re.I)
END = re.compile(r"\b(?:ends|expires|terminates|end|expire)\s+on\s+", re.I)
CONTINUES = re.compile(r"\b(?:continues|continue|is valid|remains in force|shall remain in force)\s+for\s+", re.I)
VALUE = re.compile(r"\b(annual (?:fee|cost to company|salary|ctc|contract value)|total (?:contract )?(?:value|fee|price|consideration)|"
                   r"contract value|cost to company|ctc)\b[^.]{0,30}?(?:Rs\.?|INR|₹)", re.I)
NOTICE = re.compile(rf"((?:[a-z-]+\s+\(\d+\)|\d+|[a-z-]+)\s+{UNIT})['’]?\s+(?:prior\s+|advance\s+)?(?:written\s+)?notice", re.I)
AUTO_YES = re.compile(r"renews? automatically|automatic(?:ally)? renew|stand automatically renewed|shall (?:be )?automatically renew", re.I)
AUTO_NO = re.compile(r"no automatic renewal|not (?:be )?renew(?:ed)? automatically|not automatically renew|"
                     r"by mutual (?:written )?consent", re.I)


NOTICE_BEFORE = re.compile(r"notice[^.]{0,60}?(?:at least|not less than|minimum of)?\s*((?:[a-z-]+\s+\(\d+\)|\d+)\s+"
                           r"(?:day|week|month)s?)\s+(?:before|prior)", re.I)


def notice_days_in(text: str) -> int | None:
    """The notice period written in one clause: "sixty (60) days' written notice" or "notice … at least 14 days before"."""
    m = NOTICE.search(text) or NOTICE_BEFORE.search(text)
    span = parse_duration(m.group(1)) if m else None
    return to_days(*span) if span else None


def _first_date_after(pattern: re.Pattern, text: str) -> tuple[date, str] | None:
    for m in pattern.finditer(text):
        tail = text[m.end():m.end() + 30]
        if (d := parse_date(tail)) and (raw := DATE.search(tail) or ISO_DATE.search(tail)):
            return d, raw.group(0)
    return None


def extract(pages: list[CleanPage], clauses: list[ClauseResult]) -> tuple[list[FactResult], ContractFacts, list[PaymentResult]]:
    facts: list[FactResult] = []
    contract = ContractFacts()
    first_page = next((p for p in pages if p.text), None)
    first_clause = clauses[0].text if clauses else ""
    preamble = first_page.text.split(first_clause[:40])[0] if first_page and first_clause[:40] in first_page.text else (
        first_page.text if first_page else "")
    whole = "\n".join(p.text for p in pages)
    page_of = {id(c): c.page_start for c in clauses}

    def add(kind: EntityType, label: str, raw: str, normalized: str | None, page: int) -> None:
        facts.append(FactResult(kind, label, raw, normalized, page))

    for name in find_parties(preamble):
        add(EntityType.PARTY, "Party", name, name, 1)

    # Dates: the first "starts on / from" and "ends / expires on", else "made on" for the start.
    start = _first_date_after(START, whole) or _first_date_after(re.compile(r"\bruns\s+from\s+", re.I), whole)
    if start is None:
        # No separate start date: a contract takes effect when it is made ("made on 25 Nov 2025", "dated …",
        # "starts on the date above"). Added in 6.3 after the demo contracts, which all say it this way.
        start = _first_date_after(re.compile(r"\b(?:made|entered into|executed)\s+on\s+|\bdated\s+", re.I), preamble)
    end = _first_date_after(END, whole) or _first_date_after(re.compile(r"\bruns\s+from\s+[^.]{5,30}?\bto\s+", re.I), whole)
    if start:
        contract.effective_date = start[0]
        add(EntityType.EFFECTIVE_DATE, "Start date", start[1], start[0].isoformat(), 1)
    if end:
        contract.expiry_date = end[0]
        add(EntityType.EXPIRY_DATE, "End date", end[1], end[0].isoformat(), 1)
    elif start and (m := CONTINUES.search(whole)) and (span := parse_duration(whole[m.end():m.end() + 30])):
        contract.expiry_date = add_duration(start[0], *span)  # "continues for two (2) years" after the start
        add(EntityType.EXPIRY_DATE, "End date", f"{whole[m.start():m.end() + 25].strip()}", contract.expiry_date.isoformat(), 1)

    # Notice period: a clause about notice first, then termination, then renewal clauses. Hours don't count.
    ranked = sorted((c for c in clauses if c.clause_type in (ClauseType.TERMINATION, ClauseType.RENEWAL)),
                    key=lambda c: (0 if "NOTICE" in c.title.upper() else 1 if c.clause_type == ClauseType.TERMINATION else 2))
    for clause in ranked:
        if m := NOTICE.search(clause.text):
            if span := parse_duration(m.group(1)):
                contract.notice_period_days = to_days(*span)
                add(EntityType.NOTICE_PERIOD, "Notice period", m.group(0), str(contract.notice_period_days), page_of[id(clause)])
                break

    for clause in clauses:
        if clause.clause_type == ClauseType.SECURITY_DEPOSIT and (amount := parse_amount(clause.text)):
            add(EntityType.SECURITY_DEPOSIT, "Security deposit", MONEY.search(clause.text).group(0), str(int(amount)), clause.page_start)
            break

    if m := VALUE.search(whole):
        amount = parse_amount(whole[m.end() - 4:m.end() + 20])
        if amount:
            contract.contract_value = amount

    law = r"governed by (?:and construed in accordance with )?the laws? of (?:the )?(Republic of )?([A-Z][a-z]+(?: [A-Z][a-z]+)?)"
    if m := re.search(law, whole):
        contract.governing_law = m.group(2)
        add(EntityType.GOVERNING_LAW, "Governing law", m.group(0), m.group(2), _page(clauses, m.group(0), 1))
    if m := re.search(r"courts? (?:at|in|of) ([A-Z][a-z]+(?: [A-Z][a-z]+)?)", whole):
        add(EntityType.JURISDICTION, "Courts", m.group(0), m.group(1), _page(clauses, m.group(0), 1))

    renewal_text = " ".join(c.text for c in clauses if c.clause_type == ClauseType.RENEWAL) or whole
    if AUTO_NO.search(renewal_text):
        contract.auto_renewal = False
    elif AUTO_YES.search(renewal_text):
        contract.auto_renewal = True
        contract.renewal_notice_days = notice_days_in(renewal_text)  # the notice to STOP the renewal (for its reminder)

    return facts, contract, extract_payments(clauses)


def _page(clauses: list[ClauseResult], snippet: str, default: int) -> int:
    return next((c.page_start for c in clauses if snippet in c.text), default)


# ---------- payments ----------

FREQUENCY = [
    (PaymentFrequency.OTHER, r"for each day|per day|each day of delay|up to|costing up to"),
    (PaymentFrequency.MONTHLY, r"monthly|per month|each month|every month|a month"),
    (PaymentFrequency.QUARTERLY, r"quarterly|per quarter|each quarter"),
    (PaymentFrequency.HALF_YEARLY, r"half[- ]yearly|every six months"),
    (PaymentFrequency.YEARLY, r"annual|per annum|yearly|each year|every year|a year"),
    (PaymentFrequency.MILESTONE, r"milestone"),
]
DUE = re.compile(r"((?:payable |due )?(?:in advance )?(?:on or before|by|on|within) (?:the )?[^.,;]{2,40}?(?:of each month|of every month|"
                 r"of the month|days?(?: of [a-z ]+)?|each month))", re.I)


def _frequency(before: str, after: str) -> PaymentFrequency:
    """The frequency word NEAREST before the amount wins ("annual fee is Rs. 2,40,000, payable monthly…" → yearly);
    only if there is none before it, the words right after count ("Rs. 500 for each day of delay")."""
    hits = [(m.end(), frequency) for frequency, pattern in FREQUENCY for m in re.finditer(pattern, before, re.I)]
    if hits:
        return max(hits)[1]
    for frequency, pattern in FREQUENCY:
        if re.search(pattern, after, re.I):
            return frequency
    return PaymentFrequency.ONE_TIME


EDGE_FILLER = {"is", "of", "the", "a", "an", "shall", "pay", "be", "in", "payable", "by", "at", "for", "to", "and", "with", "are",
               "will", "your", "its", "their", "his", "her", "this", "that", "amount"}


def payment_description(before: str, title: str) -> str:
    """What an amount is, from the words just before it ("The monthly rent is Rs. …" → "monthly rent"), with the clause title
    in front when those words don't name it. Found in 6.7: dropping every small word gave "cost company" (cost TO company) and
    "joining you repay" ("…within 18 months of joining, you shall repay") — which llama3 then summarised as "a one-time
    payment of Rs. 2,00,000 upon joining". Now: only this part of the sentence (after its last comma), small words trimmed at
    the edges only, and "you shall repay (training bond)"."""
    part = re.split(r"[,;(]", before)[-1]
    words = re.findall(r"[a-z][a-z-]*", part.lower())[-5:]
    while words and words[0] in EDGE_FILLER:
        words.pop(0)
    while words and words[-1] in EDGE_FILLER and not (words[-1] == "to" and len(words) > 1 and words[-2] == "up"):
        words.pop()
    phrase, name = " ".join(words), title.strip().lower()
    if not phrase:
        return name
    title_words = [w for w in re.findall(r"[a-z]{3,}", name) if w not in {"and", "the"}]
    if any(t.startswith(w) or w.startswith(t) for t in title_words for w in words if len(w) >= 3):
        return phrase
    return f"{phrase} ({name})"


def extract_payments(clauses: list[ClauseResult]) -> list[PaymentResult]:
    """Amounts in payment and maintenance clauses, each with the frequency the words around it say."""
    out: list[PaymentResult] = []
    for clause in clauses:
        if clause.clause_type not in (ClauseType.PAYMENT, ClauseType.MAINTENANCE):
            continue
        for sentence in sentences(clause.text):
            for m in MONEY.finditer(sentence):
                if re.search(r"%", sentence[m.end():m.end() + 3]):
                    continue
                before = sentence[max(0, m.start() - 70):m.start()]
                after = sentence[m.end():m.end() + 40]
                # the words right before the amount say what it is ("monthly instalments of", "a late fee of")
                frequency = _frequency(before[-45:], after[:25])
                description = payment_description(before, clause.title)
                due = DUE.search(sentence[m.end():])
                payment = PaymentResult(description=description[:120], amount=parse_amount(m.group(0)),
                                        frequency=frequency, page=clause.page_start, due_rule=due.group(1).strip() if due else None)
                same = next((p for p in out if p.amount == payment.amount and p.frequency == payment.frequency), None)
                if same is None:
                    out.append(payment)
                elif same.due_rule is None and payment.due_rule:
                    # the same payment, mentioned again with its due date (FEES "monthly instalments of Rs. 20,000",
                    # then Annexure A "due on the 1st of each month") — found in 6.5: the reminder had no date
                    same.due_rule = payment.due_rule
    return out
