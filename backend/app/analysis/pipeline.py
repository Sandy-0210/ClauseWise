"""
Phase 6 — analyse a processed contract: cleaned pages in, AnalysisResult out.

Built step by step (TASKS 6.2–6.5); until a step lands its part of the result stays empty, which is
what step 6.1's baseline measures.
"""

from __future__ import annotations

from app.analysis.types import AnalysisResult
from app.models.enums import ContractType
from app.processing.clean import CleanPage


def analyze(pages: list[CleanPage], contract_type: ContractType | None = None) -> AnalysisResult:
    return AnalysisResult()
