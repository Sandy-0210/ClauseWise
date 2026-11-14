"""
Phase 6 — analyse a processed contract: cleaned pages in, AnalysisResult out.

Built step by step (TASKS 6.2–6.5); until a step lands its part of the result stays empty, which is
what step 6.1's baseline measures.
"""

from __future__ import annotations

from app.analysis.clauses import classify, split_clauses
from app.analysis.facts import extract
from app.analysis.risks import ai_risks, check_risks, risk_score
from app.analysis.types import AnalysisResult
from app.core.config import get_settings
from app.models.enums import ContractType
from app.processing.clean import CleanPage


def analyze(pages: list[CleanPage], contract_type: ContractType | str | None = None, *, llm=None,
            ai_risks_too: bool | None = None) -> AnalysisResult:
    """`llm` is optional: without it every rule-based part still works and nothing waits for a model. With it, clauses the
    rules can't place are classified by the LLM; AI-suggested risks only if `ai_risks_too` (default: ANALYSIS_AI_RISKS)."""
    kind = ContractType(contract_type) if contract_type else None
    clauses = classify(split_clauses(pages), kind, llm)
    facts, contract, payments = extract(pages, clauses)
    risks = check_risks(clauses, contract)
    if llm is not None and (get_settings().analysis_ai_risks if ai_risks_too is None else ai_risks_too):
        risks += ai_risks(llm, clauses, risks, kind)
    score, level = risk_score(risks)
    return AnalysisResult(clauses=clauses, facts=facts, payments=payments, contract=contract, risks=risks, risk_score=score,
                          risk_level=level)
