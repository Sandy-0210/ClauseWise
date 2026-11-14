"""
Phase 6 — analyse a processed contract: cleaned pages in, AnalysisResult out.

Built step by step (TASKS 6.2–6.5); until a step lands its part of the result stays empty, which is
what step 6.1's baseline measures.
"""

from __future__ import annotations

from app.analysis.clauses import classify, split_clauses
from app.analysis.facts import extract
from app.analysis.types import AnalysisResult
from app.models.enums import ContractType
from app.processing.clean import CleanPage


def analyze(pages: list[CleanPage], contract_type: ContractType | str | None = None, *, llm=None) -> AnalysisResult:
    """`llm` is optional: without it every rule-based part still works and nothing waits for a model."""
    kind = ContractType(contract_type) if contract_type else None
    clauses = classify(split_clauses(pages), kind, llm)
    facts, contract, payments = extract(pages, clauses)
    return AnalysisResult(clauses=clauses, facts=facts, payments=payments, contract=contract)
