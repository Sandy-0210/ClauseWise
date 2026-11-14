"""
Step 5.3 — retrieval: a question → the few passages of THIS user's contracts that can answer it.

    question ─► embed ─► ChromaDB nearest chunks, filtered by user_id and the chat's contracts
             ─► double-check every hit in MySQL (still exists, still owned, document completed)
             ─► relevance gate: best similarity ≥ threshold?            no → "not in your documents"
             ─► coverage gate: are the question's key words in them?    no → "not in your documents"
             ─► the top passages, best first, for the LLM (5.4)

Why two gates? Similarity says "this passage is about a similar topic"; it can't tell "the CEO's
salary" from "your salary" (step 5.1 measured 0.44 for that pair). The coverage gate, learned in
Phase 1's mock, asks whether the question's own key words (CEO, salary) actually appear in the
retrieved text. Both thresholds are tuned per embedding model by the evaluation
(scripts/rag_eval.py), because each model spreads its scores differently (off-topic: 0.11 vs 0.35).

Access control is not optional: the user id comes from the JWT, never from the request body, and
the MySQL double-check means even a stale vector can never reveal someone else's text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import Contract, Document, DocumentChunk
from app.models.enums import DocumentStatus
from app.rag.embeddings import get_embedder
from app.rag.vector_store import get_store

# Words that carry no meaning of their own in a question about a contract (same list as the Phase 1 mock).
STOPWORDS = set(
    "a an the is are was were be been do does did i me my we our you your it its this that these those of to in on for with at by from "
    "as and or if how what when where which who whom why can could should would will shall may might must much many any all there "
    "their them they he she his her about into than then so not no yes have has had give need tell please contract contracts "
    "agreement agreements document documents explain explained clause clauses section mean means meaning happen happens say says "
    "regarding get got".split()
)

# Per-model relevance thresholds from the evaluation (step 5.3, docs/rag-evaluation.md). RELEVANCE_THRESHOLD in .env overrides.
# MiniLM: best at 0.20, and ≥ 56/60 correct anywhere from 0.15 to 0.275 — a wide, safe range.
# bge-small: best only at exactly 0.55 (its scores crowd into 0.5–0.65), so it is not the default.
MODEL_THRESHOLDS = {
    "sentence-transformers/all-MiniLM-L6-v2": 0.20,
    "BAAI/bge-small-en-v1.5": 0.55,
}


def stem(word: str) -> str:
    """Tiny stemmer (renewals → renewal, paying → pay), enough to compare question words with passages."""
    if len(word) > 5 and word.endswith("ing"):
        return word[:-3]
    if len(word) > 4 and word.endswith("ed"):
        return word[:-2]
    if len(word) > 4 and word.endswith("es"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s"):
        return word[:-1]
    return word


def words_of(text: str) -> list[str]:
    """Lower-case words; hyphenated words stay whole ("non-compete" must not match "non-disclosure")."""
    return [w.strip("-") for w in re.split(r"[^a-z0-9-]+", text.lower()) if w.strip("-")]


def key_terms(text: str) -> list[str]:
    return list(dict.fromkeys(stem(w) for w in words_of(text) if len(w) > 1 and w not in STOPWORDS))


def coverage(question: str, texts: list[str]) -> float:
    """Share of the question's key words found (as a word start) in the passages. 1.0 if the question has none."""
    terms = key_terms(question)
    if not terms:
        return 1.0
    words = {stem(w) for t in texts for w in words_of(t)}
    found = sum(any(w.startswith(term) or term.startswith(w) and len(w) >= 4 for w in words) for term in terms)
    return found / len(terms)


@dataclass
class Source:
    chunk_id: int
    document_id: int
    contract_id: int
    contract_title: str
    file_name: str
    page_start: int
    page_end: int
    content: str
    similarity: float

    @property
    def pages(self) -> str:
        return f"p. {self.page_start}" if self.page_start == self.page_end else f"pp. {self.page_start}–{self.page_end}"


@dataclass
class Retrieval:
    question: str
    sources: list[Source] = field(default_factory=list)  # what the LLM may use (empty unless grounded)
    candidates: list[Source] = field(default_factory=list)  # everything found, best first (for the evaluation and logs)
    grounded: bool = False
    reason: str = "ok"  # ok | no_documents | low_similarity | low_coverage
    best_similarity: float = 0.0
    coverage: float = 0.0


def threshold_for(settings: Settings) -> float:
    if settings.relevance_threshold is not None:
        return settings.relevance_threshold
    return MODEL_THRESHOLDS.get(settings.embedding_model, 0.35)


def scope_contract_ids(db: Session, user_id: int, contract_ids: list[int] | None) -> list[int]:
    """The user's contracts that have a processed document, limited to `contract_ids` if given. Never anyone else's."""
    query = (select(Contract.id).join(Document).where(Contract.user_id == user_id, Document.status == DocumentStatus.COMPLETED)
             .distinct())
    if contract_ids is not None:
        query = query.where(Contract.id.in_(contract_ids))
    return sorted(db.scalars(query))


def retrieve(db: Session, user_id: int, question: str, contract_ids: list[int] | None = None, *,
             settings: Settings | None = None, embedder=None, store=None) -> Retrieval:
    s = settings or get_settings()
    result = Retrieval(question=question)
    scope = scope_contract_ids(db, user_id, contract_ids)
    if not scope:
        result.reason = "no_documents"
        return result
    vector = (embedder or get_embedder()).embed_query(question)
    hits = (store or get_store()).search(vector, user_id=user_id, contract_ids=scope, top_k=s.retrieval_top_k)

    # Double-check in MySQL: only chunks that still exist, of completed documents, of this user's contracts in scope.
    rows = db.execute(
        select(DocumentChunk, Document.original_filename, Contract.id, Contract.title)
        .join(Document, Document.id == DocumentChunk.document_id).join(Contract, Contract.id == Document.contract_id)
        .where(DocumentChunk.vector_id.in_([h.vector_id for h in hits]), Contract.user_id == user_id, Contract.id.in_(scope),
               Document.status == DocumentStatus.COMPLETED)
    ).all()
    by_vector = {chunk.vector_id: (chunk, name, cid, title) for chunk, name, cid, title in rows}
    for hit in hits:
        if hit.vector_id in by_vector:
            chunk, name, cid, title = by_vector[hit.vector_id]
            result.candidates.append(Source(chunk_id=chunk.id, document_id=chunk.document_id, contract_id=cid, contract_title=title,
                                            file_name=name, page_start=chunk.page_start, page_end=chunk.page_end,
                                            content=chunk.content, similarity=round(hit.similarity, 4)))
    if not result.candidates:
        result.reason = "low_similarity"
        return result

    return decide(result, threshold_for(s), s.min_coverage, s.retrieval_final_k)


def decide(result: Retrieval, threshold: float, min_coverage: float, final_k: int) -> Retrieval:
    """The two gates, applied to the candidates found. Separate so the evaluation can try many thresholds on one search."""
    result.best_similarity = result.candidates[0].similarity if result.candidates else 0.0
    relevant = [c for c in result.candidates if c.similarity >= threshold][:final_k]
    result.coverage = coverage(result.question, [c.content for c in relevant] + [c.contract_title for c in relevant])
    result.grounded, result.sources = False, []
    if not relevant:
        result.reason = "low_similarity"
    elif result.coverage < min_coverage:
        result.reason = "low_coverage"
    else:
        result.reason, result.grounded, result.sources = "ok", True, relevant
    return result
