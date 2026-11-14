"""
Step 6.1 — evaluation of the contract analysis on the sample contracts (eval/analysis_truth.json).

    .venv/bin/python -m scripts.analysis_eval            print the scores and what was missed
    .venv/bin/python -m scripts.analysis_eval --write    also save docs/analysis-evaluation.md

For each sample: extract (4.2) → clean (4.3) → analyse (Phase 6) → compare with the hand annotation.

- Clauses: recall (found / annotated), type accuracy (one of the acceptable types), page accuracy,
  and extra "clauses" that aren't in the annotation.
- Facts: recall and precision per value (dates as ISO, money and days as whole numbers, places by name).
- Contract fields: effective / expiry date, auto-renewal, notice period, value, governing law.
- Payments: amount + frequency; finding an optional payment is fine, anything else counts as wrong.
- Risks: required ones found at (at least) their severity; FALSE ALARMS = a clause annotated as an
  ordinary, fair term was flagged; precision = flagged risks that are required or optional / all flagged.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.analysis.pipeline import analyze
from app.analysis.types import AnalysisResult
from app.core.config import BACKEND_DIR
from app.processing.clean import clean_pages
from app.processing.extract import extract_pdf

TRUTH = BACKEND_DIR / "eval" / "analysis_truth.json"
SAMPLES = BACKEND_DIR / "samples"
REPORT = BACKEND_DIR.parent / "docs" / "analysis-evaluation.md"
SEVERITY = {"low": 1, "medium": 2, "high": 3, "critical": 4}


def norm_title(title: str | None) -> str:
    """'7. Lock-in period' → 'LOCK-IN PERIOD' (numbers, dots and extra spaces don't matter)."""
    text = re.sub(r"^\s*\d+(\.\d+)*\.?\s*", "", title or "")
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s-]", " ", text)).strip().upper()


def norm_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, Decimal | float):
        return str(int(value)) if value == int(value) else str(value)
    if isinstance(value, date):
        return value.isoformat()
    return re.sub(r"\s+", " ", str(value)).strip().lower()


def same_value(expected, got) -> bool:
    e, g = norm_value(expected), norm_value(got)
    return bool(e) and (e == g or (not e.replace("-", "").isdigit() and (e in g or g in e) and len(g) >= 3))


@dataclass
class Score:
    found: int = 0
    total: int = 0
    wrong: int = 0  # predicted but not in the annotation
    misses: list[str] = field(default_factory=list)
    mistakes: list[str] = field(default_factory=list)

    def add(self, other: "Score") -> None:
        self.found += other.found
        self.total += other.total
        self.wrong += other.wrong
        self.misses += other.misses
        self.mistakes += other.mistakes

    @property
    def recall(self) -> float | None:
        return self.found / self.total if self.total else None

    @property
    def precision(self) -> float | None:
        predicted = self.found + self.wrong
        return self.found / predicted if predicted else None


def score_clauses(truth: dict, result: AnalysisResult) -> tuple[Score, Score, Score]:
    """→ (found, right type, right page) scores."""
    by_title = {norm_title(c.title): c for c in result.clauses}
    found, typed, paged = Score(total=len(truth["clauses"])), Score(), Score()
    for expected in truth["clauses"]:
        got = by_title.get(norm_title(expected["title"]))
        if got is None:
            found.misses.append(expected["title"])
            continue
        found.found += 1
        typed.total += 1
        paged.total += 1
        if got.clause_type.value in expected["types"]:
            typed.found += 1
        else:
            typed.mistakes.append(f"{expected['title']}: {got.clause_type.value} (expected {' / '.join(expected['types'])})")
        if got.page_start <= expected["page"] <= got.page_end:
            paged.found += 1
        else:
            paged.mistakes.append(f"{expected['title']}: pp. {got.page_start}–{got.page_end} (expected {expected['page']})")
    known = {norm_title(c["title"]) for c in truth["clauses"]}
    extra = [c.title for c in result.clauses if norm_title(c.title) not in known]
    found.wrong, found.mistakes = len(extra), [f"extra clause: {t}" for t in extra]
    return found, typed, paged


def score_facts(truth: dict, result: AnalysisResult) -> Score:
    score = Score(total=len(truth["facts"]))
    used: set[int] = set()
    for expected in truth["facts"]:
        match = next((i for i, f in enumerate(result.facts) if i not in used and f.entity_type.value == expected["type"]
                      and same_value(expected["value"], f.normalized_value or f.raw_value)), None)
        if match is None:
            score.misses.append(f"{expected['type']} = {expected['value']}")
        else:
            used.add(match)
            score.found += 1
    checked_types = {f["type"] for f in truth["facts"]}
    for i, f in enumerate(result.facts):
        if i not in used and f.entity_type.value in checked_types:
            score.wrong += 1
            score.mistakes.append(f"wrong {f.entity_type.value}: {f.normalized_value or f.raw_value}")
    return score


def score_contract(truth: dict, result: AnalysisResult) -> Score:
    score = Score(total=len(truth["contract"]))
    for name, expected in truth["contract"].items():
        got = getattr(result.contract, name)
        if norm_value(expected) == norm_value(got):
            score.found += 1
        else:
            score.misses.append(f"{name}: got {norm_value(got) or '—'}, expected {norm_value(expected)}")
    return score


def _same_payment(expected: dict, got) -> bool:
    return int(got.amount) == expected["amount"] and got.frequency.value == expected["frequency"]


def score_payments(truth: dict, result: AnalysisResult) -> Score:
    score = Score(total=len(truth["payments"]))
    used: set[int] = set()
    for expected in truth["payments"]:
        match = next((i for i, p in enumerate(result.payments) if i not in used and _same_payment(expected, p)), None)
        if match is None:
            score.misses.append(f"{expected['description']}: {expected['amount']} {expected['frequency']}")
        else:
            used.add(match)
            score.found += 1
    for i, p in enumerate(result.payments):
        if i not in used and not any(_same_payment(o, p) for o in truth.get("optional_payments", [])):
            score.wrong += 1
            score.mistakes.append(f"wrong payment: {p.description} {p.amount} {p.frequency.value}")
    return score


def score_risks(truth: dict, result: AnalysisResult) -> tuple[Score, Score]:
    """→ (required risks found, false alarms on fair clauses). Precision counts required + optional as right."""
    risks = truth["risks"]
    found = Score(total=len(risks["required"]))
    flagged = {norm_title(r.clause_title): r for r in result.risks if r.clause_title}
    for expected in risks["required"]:
        got = flagged.get(norm_title(expected["clause"]))
        if got and SEVERITY[got.severity.value] >= SEVERITY[expected["min_severity"]]:
            found.found += 1
        elif got:
            found.misses.append(f"{expected['clause']}: only {got.severity.value} (expected ≥ {expected['min_severity']})")
        else:
            found.misses.append(f"{expected['clause']}: not flagged ({expected['why']})")
    allowed = {norm_title(c) for c in [*(r["clause"] for r in risks["required"]), *risks["optional"]]}
    fair = {norm_title(c) for c in risks["not_risks"]}
    alarms = Score(total=len(fair))
    for r in result.risks:
        title = norm_title(r.clause_title)
        if title in fair:
            alarms.found += 1  # here "found" = false alarms (lower is better)
            alarms.mistakes.append(f"false alarm on {r.clause_title}: {r.title}")
        elif title not in allowed:
            found.wrong += 1
            found.mistakes.append(f"unexpected risk on {r.clause_title or '(no clause)'}: {r.title}")
    return found, alarms


def evaluate() -> tuple[dict[str, Score], list[str]]:
    totals = {k: Score() for k in ("clauses", "clause type", "clause page", "facts", "contract fields", "payments", "risks",
                                   "false alarms")}
    notes = []
    for truth in json.loads(TRUTH.read_text())["samples"]:
        pages = clean_pages([p.text for p in extract_pdf(SAMPLES / f"{truth['name']}.pdf").pages])
        result = analyze(pages, truth["contract_type"])
        scores = dict(zip(("clauses", "clause type", "clause page"), score_clauses(truth, result), strict=True))
        scores |= {"facts": score_facts(truth, result), "contract fields": score_contract(truth, result),
                   "payments": score_payments(truth, result)}
        scores |= dict(zip(("risks", "false alarms"), score_risks(truth, result), strict=True))
        for key, s in scores.items():
            totals[key].add(s)
            notes += [f"| {truth['name']} | {key} | missed | {m} |" for m in s.misses]
            notes += [f"| {truth['name']} | {key} | wrong | {m} |" for m in s.mistakes]
    return totals, notes


def pct(x: float | None) -> str:
    return "—" if x is None else f"{x:.0%}"


def report(totals: dict[str, Score], notes: list[str]) -> str:
    rows = [f"| {name} | {s.found}/{s.total} | {pct(s.recall)} | {pct(s.precision)} |" for name, s in totals.items()
            if name != "false alarms"]
    alarms = totals["false alarms"]
    lines = ["# Contract analysis — evaluation", "",
             "Generated by `backend/scripts/analysis_eval.py` on `backend/eval/analysis_truth.json` (4 sample contracts, "
             "annotated by hand). Re-run after changing the analysis: `cd backend && .venv/bin/python -m scripts.analysis_eval --write`",
             "", "| What | Found / annotated | Recall | Precision |", "|---|---|---|---|", *rows, "",
             f"**False alarms:** {alarms.found} of {alarms.total} ordinary, fair clauses were flagged as risks (lower is better).", "",
             "Recall = how much of the annotation was found. Precision = how much of what was found is right. Clause type and page "
             "are scored on the clauses that were found.", "",
             "## Missed or wrong", "", "| Sample | What | | Detail |", "|---|---|---|---|", *(notes or ["| — | — | — | nothing |"])]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate the contract analysis on the samples")
    parser.add_argument("--write", action="store_true", help=f"save {REPORT.name} in docs/")
    args = parser.parse_args()
    text = report(*evaluate())
    print(text)
    if args.write:
        REPORT.write_text(text + "\n")
        print(f"\nSaved {REPORT}")


if __name__ == "__main__":
    main()
