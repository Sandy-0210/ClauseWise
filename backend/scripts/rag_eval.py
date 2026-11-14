"""
Steps 5.3 + 5.6 — retrieval and answer evaluation on eval/rag_cases.json.

    .venv/bin/python -m scripts.rag_eval                      both embedding models
    .venv/bin/python -m scripts.rag_eval --model BAAI/bge-small-en-v1.5
    .venv/bin/python -m scripts.rag_eval --write              also save docs/rag-evaluation.md
    .venv/bin/python -m scripts.rag_eval --answers --write    + every question answered by llama3.2 and llama3 (Ollama)

Everything happens inside ONE transaction on clausewise_test that is rolled back at the end, with a
temporary ChromaDB folder: the demo seed there is chunked and indexed, the sample contracts are added
for a separate evaluation user, and nothing is left behind.

Measured per model:
- hit@1 / hit@3 / hit@5: is the expected page among the first 1 / 3 / 5 passages found?
- MRR (mean reciprocal rank): 1 if the right page is first, 1/2 if second… averaged. 1.0 is perfect.
- The gates: every combination of relevance threshold × minimum coverage is tried on the same
  searches, and each case is judged: page cases must answer AND cite the page, "any" cases must
  answer, "refuse" cases must NOT answer. The best combination becomes the model's default.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import tempfile
import time
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR, get_settings
from app.models import Contract, Document, DocumentPage, User
from app.models.enums import ContractStatus, DocumentStatus
from app.processing.clean import clean_pages
from app.processing.extract import extract_pdf
from app.rag import vector_store
from app.rag.answer import CITATION, NUMBER, Answer, answer
from app.rag.retrieval import Retrieval, decide, retrieve
from scripts.reindex import reindex

CASES = BACKEND_DIR / "eval" / "rag_cases.json"
REPORT = BACKEND_DIR.parent / "docs" / "rag-evaluation.md"
SAMPLES = BACKEND_DIR / "samples"
SAMPLE_NAMES = ["rental-agreement", "nda", "employment-offer", "service-agreement-mixed"]
DEMO_EMAIL = "priya.sharma@example.com"
MODELS = ["sentence-transformers/all-MiniLM-L6-v2", "BAAI/bge-small-en-v1.5"]
LLMS = ["llama3.2", "llama3"]
NEGATION = re.compile(r"\b(no|not|does not|doesn't|isn't|there is no|without|neither)\b", re.I)
THRESHOLDS = [round(0.05 * i, 3) for i in range(0, 19)] + [0.275, 0.325, 0.375, 0.425, 0.475, 0.525, 0.575, 0.625]
COVERAGES = [0.0, 0.25, 0.34, 0.5, 0.6, 0.67, 0.75, 1.0]


@dataclass
class CaseResult:
    case: dict
    retrieval: Retrieval
    rank: int | None  # 1-based rank of the first passage on the expected page (page cases)
    seconds: float


@dataclass
class ModelResult:
    model: str
    results: list[CaseResult] = field(default_factory=list)
    best: tuple[float, float] = (0.0, 0.0)
    best_correct: int = 0
    grid: dict[tuple[float, float], int] = field(default_factory=dict)


def add_samples(db: Session) -> tuple[int, dict[str, int]]:
    """The sample contracts as processed documents of a new evaluation user (pages only; reindex makes the chunks)."""
    user = User(email="rag-eval@example.com", password_hash="not-a-real-hash", full_name="RAG Evaluation")
    db.add(user)
    db.flush()
    ids = {}
    for name in SAMPLE_NAMES:
        result = extract_pdf(SAMPLES / f"{name}.pdf")
        pages = clean_pages([p.text for p in result.pages])
        contract = Contract(user_id=user.id, title=name.replace("-", " ").title(), contract_type="other", status=ContractStatus.ACTIVE)
        db.add(contract)
        db.flush()
        document = Document(contract_id=contract.id, original_filename=f"{name}.pdf", stored_filename=f"{name[:20]}-eval.pdf",
                            file_size_bytes=1, sha256_hash="0" * 64, page_count=len(pages), status=DocumentStatus.COMPLETED)
        db.add(document)
        db.flush()
        db.add_all(DocumentPage(document_id=document.id, page_number=p.page_number, text=p.text, char_count=len(p.text),
                                ocr_used=raw.ocr_used) for p, raw in zip(pages, result.pages, strict=True))
        ids[name] = contract.id
    db.commit()
    return user.id, ids


def on_page(source, contract_id: int | None, page: int) -> bool:
    return (contract_id is None or source.contract_id == contract_id) and source.page_start <= page <= source.page_end


def judged(case: dict, r: Retrieval, contract_id: int | None) -> bool:
    expect = case["expect"]
    if expect == "refuse":
        return not r.grounded
    if expect == "any":
        return r.grounded
    return r.grounded and any(on_page(s, contract_id, expect["page"]) for s in r.sources)


def evaluate_model(db: Session, model: str, users: dict[str, int], samples: dict[str, int], cases: list[dict]) -> ModelResult:
    s = get_settings()
    s.embedding_model, s.relevance_threshold, s.min_coverage = model, 0.0, 0.0  # gates open: we want every candidate
    vector_store._store.cache_clear()
    reindex(db, rechunk=True)
    out = ModelResult(model)
    for case in cases:
        scope = None if case["scope"] == "all" else [samples.get(x, x) if isinstance(x, str) else x for x in case["scope"]]
        started = time.perf_counter()
        r = retrieve(db, users[case["corpus"]], case["q"], scope)
        seconds = time.perf_counter() - started
        rank = None
        if isinstance(case["expect"], dict):
            target = scope[0] if scope and len(scope) == 1 else None
            rank = next((i for i, c in enumerate(r.candidates, 1) if on_page(c, target, case["expect"]["page"])), None)
        out.results.append(CaseResult(case, r, rank, seconds))
    final_k = s.retrieval_final_k
    for t in THRESHOLDS:
        for c in COVERAGES:
            out.grid[(t, c)] = sum(judged(cr.case, decide(cr.retrieval, t, c, final_k), _target(cr, samples)) for cr in out.results)
    best = max(out.grid.values())
    winners = sorted(k for k, v in out.grid.items() if v == best)
    out.best, out.best_correct = winners[len(winners) // 2], best  # the middle of the best range: least fragile
    for cr in out.results:  # leave each retrieval decided at the chosen setting, for the failure list
        decide(cr.retrieval, *out.best, final_k)
    return out


def _target(cr: CaseResult, samples: dict[str, int]) -> int | None:
    scope = cr.case["scope"]
    return None if scope == "all" or len(scope) != 1 else samples.get(scope[0], scope[0])


def hit_at(results: list[CaseResult], k: int) -> float:
    ranked = [r for r in results if isinstance(r.case["expect"], dict)]
    return sum(r.rank is not None and r.rank <= k for r in ranked) / len(ranked)


def mrr(results: list[CaseResult]) -> float:
    ranked = [r for r in results if isinstance(r.case["expect"], dict)]
    return statistics.mean(1 / r.rank if r.rank else 0 for r in ranked)


def report(models: list[ModelResult], samples: dict[str, int]) -> str:
    n = len(models[0].results)
    lines = ["# RAG evaluation", "",
             "Generated by `backend/scripts/rag_eval.py` (step 5.3) on `backend/eval/rag_cases.json`: "
             f"{n} questions — {sum(r.case['corpus'] == 'demo' for r in models[0].results)} on the demo workspace (the frontend's "
             f"`ragEval` set) and {sum(r.case['corpus'] == 'samples' for r in models[0].results)} on the sample contracts; "
             f"{sum(r.case['expect'] == 'refuse' for r in models[0].results)} of them must be refused.", "",
             "## 1. Retrieval", "",
             "| Embedding model | hit@1 | hit@3 | hit@5 | MRR | Best gates (threshold, coverage) | Correct decisions "
             "| Answered right | Refused right | Avg time |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for m in models:
        answer = [r for r in m.results if r.case["expect"] != "refuse"]
        refuse = [r for r in m.results if r.case["expect"] == "refuse"]
        ok = lambda r: judged(r.case, r.retrieval, _target(r, samples))  # noqa: E731
        lines.append(f"| {m.model} | {hit_at(m.results, 1):.0%} | {hit_at(m.results, 3):.0%} | {hit_at(m.results, 5):.0%} "
                     f"| {mrr(m.results):.2f} | {m.best[0]:.3f}, {m.best[1]:.2f} | **{m.best_correct}/{n}** "
                     f"| {sum(map(ok, answer))}/{len(answer)} | {sum(map(ok, refuse))}/{len(refuse)} "
                     f"| {statistics.mean(r.seconds for r in m.results) * 1000:.0f} ms |")
    lines += ["", "hit@k and MRR count only questions with an expected page. \"Correct decisions\" uses the best gate "
              "setting for that model: answer when it should (citing the right page), refuse when it should.", "",
              "**Decision (D6, 2026-11-14): all-MiniLM-L6-v2, threshold 0.20, coverage 0.25.** bge-small makes one more correct "
              "decision, but only at exactly 0.55: its scores crowd into 0.5–0.65, so answerable questions (from 0.56) and "
              "refusals (up to 0.63) overlap and a small shift on real contracts would break it. MiniLM stays at ≥ 56/60 from "
              "0.15 to 0.275, ranks slightly better and is smaller and faster.", "",
              "The questions it still answers but should refuse — a joining bonus, a non-compete in the NDA, the CEO's salary — "
              "are about something *related* that is in the contract (a performance bonus, confidentiality, an employee's "
              "salary). Word coverage can't tell them apart (\"joining\" even appears in the offer). The LLM's rule \"say so "
              "if the sources don't contain the answer\" has to catch them; step 5.6 measures whether it does.", ""]
    for m in models:
        lines += [f"### {m.model}: what went wrong at threshold {m.best[0]:.3f}, coverage {m.best[1]:.2f}", "",
                  "| Corpus | Question | Expected | Got | Best similarity | Coverage | Right page at rank |",
                  "|---|---|---|---|---|---|---|"]
        for r in m.results:
            if judged(r.case, r.retrieval, _target(r, samples)):
                continue
            exp = r.case["expect"]
            got = (f"answered ({', '.join(f'{s.contract_title[:18]} {s.pages}' for s in r.retrieval.sources[:2])})"
                   if r.retrieval.grounded else f"refused ({r.retrieval.reason})")
            lines.append(f"| {r.case['corpus']} | {r.case['q']} | {exp if isinstance(exp, str) else 'p. ' + str(exp['page'])} | {got} "
                         f"| {r.retrieval.best_similarity:.2f} | {r.retrieval.coverage:.2f} | {r.rank or '—'} |")
        lines.append("")
    return "\n".join(lines)


# ---------- step 5.6: answers ----------


@dataclass
class AnswerResult:
    case: dict
    answer: Answer
    ok: bool
    verdict: str  # right page | wrong page | refused | said it isn't there | answered | not_found | uncited | no_documents
    missing_facts: list[str]
    unsupported: list[str]  # numbers in the answer that are in none of the sources it was given
    seconds: float

    @property
    def correct(self) -> bool:
        return self.ok and not self.missing_facts and not self.unsupported


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("’", "'").replace("‘", "'")).strip().lower()


def fact_found(fact: str, text: str) -> bool:
    """Exact, but "ninety (90) days" may also be written "90 days" — that is still the exact figure."""
    t = _norm(text)
    if _norm(fact) in t:
        return True
    m = re.fullmatch(r"([a-z-]+) \((\d+)\) (.+)", _norm(fact))
    return bool(m) and (f"{m.group(2)} {m.group(3)}" in t or f"({m.group(2)}) {m.group(3)}" in t)


def unsupported_numbers(text: str, given: str) -> list[str]:
    """Numbers in the answer that are in none of the sources it was given ([1]-style citation markers don't count)."""
    return [n for n in dict.fromkeys(NUMBER.findall(CITATION.sub(" ", text))) if n not in given]


def judge_answer(case: dict, a: Answer, target: int | None) -> tuple[bool, str]:
    expect = case["expect"]
    if expect == "refuse":
        if a.status in ("not_found", "no_documents"):
            return True, "refused"
        if a.status == "answered" and NEGATION.search(a.text):
            return True, "said it isn't there"
        return False, "answered"
    if a.status != "answered":
        return False, a.status
    if expect == "any":
        return True, "answered"
    right = any(on_page(src, target, expect["page"]) for _, src in a.sources)
    return right, "right page" if right else "wrong page"


def evaluate_answers(db: Session, llm_model: str, users: dict[str, int], samples: dict[str, int], cases: list[dict]) -> list[AnswerResult]:
    get_settings().llm_model = llm_model
    out = []
    for case in cases:
        scope = None if case["scope"] == "all" else [samples.get(x, x) if isinstance(x, str) else x for x in case["scope"]]
        started = time.perf_counter()
        a = answer(db, users[case["corpus"]], case["q"], scope)
        seconds = time.perf_counter() - started
        target = scope[0] if scope and len(scope) == 1 else None
        ok, verdict = judge_answer(case, a, target)
        given = " ".join(src.content for src in (a.retrieval.sources if a.retrieval else []))
        unsupported = unsupported_numbers(a.text, given) if a.status == "answered" else []
        missing = [f for f in case.get("facts", []) if a.status == "answered" and not fact_found(f, a.text)]
        if case["expect"] not in ("refuse",) and a.status != "answered":
            missing = list(case.get("facts", []))
        out.append(AnswerResult(case, a, ok, verdict, missing, unsupported, seconds))
        print(f"  {llm_model:9} {'OK ' if out[-1].correct else 'XX '} {seconds:5.1f}s {verdict:20} {case['q'][:60]}", flush=True)
    return out


def answers_report(runs: dict[str, list[AnswerResult]]) -> str:
    lines = ["## 2. Answers (step 5.6)", "",
             "Every question through the full pipeline (retrieval with the chosen gates → prompt → LLM → citations), as the chat "
             "answers it. **Correct** = the right decision (answer citing the expected page / answer / refuse) **and** every "
             "expected fact quoted exactly (e.g. \"Rs. 1,50,000\", \"two (2) months\") **and** no unsupported number "
             "(a number that is in none of the sources the model was given).", "",
             "| LLM | Correct | Right page cited | Facts exact | Refused right | Uncited | Citation added | Unsupported numbers "
             "| Median / slowest |", "|---|---|---|---|---|---|---|---|---|"]
    for model, results in runs.items():
        n = len(results)
        pages = [r for r in results if isinstance(r.case["expect"], dict)]
        facts = [r for r in results if r.case.get("facts")]
        refuse = [r for r in results if r.case["expect"] == "refuse"]
        times = sorted(r.seconds for r in results)
        lines.append(
            f"| {model} | **{sum(r.correct for r in results)}/{n}** | {sum(r.ok for r in pages)}/{len(pages)} "
            f"| {sum(not r.missing_facts for r in facts)}/{len(facts)} | {sum(r.ok for r in refuse)}/{len(refuse)} "
            f"| {sum(r.answer.status == 'uncited' for r in results)} | {sum(r.answer.citation_added for r in results)} "
            f"| {sum(bool(r.unsupported) for r in results)} | {statistics.median(times):.1f} s / {times[-1]:.1f} s |")
    lines += ["", "**Decision (D1, 2026-11-14): llama3 (8B) is the default LLM.** It got 59/60 fully correct with every expected fact "
              "exact; llama3.2 (3B) is about twice as fast but left out details (a 15-day deadline, the 90-day notice after "
              "probation) and refused two answerable questions. For contracts a missing deadline costs more than two seconds. "
              "Set `LLM_MODEL=llama3.2` for speed. Neither model stated a number that wasn't in its sources, and both refused all "
              "13 unanswerable questions (incl. the joining bonus, the CEO's salary and a non-compete in the NDA, which retrieval "
              "alone let through).", ""]
    for model, results in runs.items():
        lines += [f"### {model}: not fully correct", "",
                  "| Corpus | Question | Expected | Verdict | Missing facts | Unsupported | Answer |",
                  "|---|---|---|---|---|---|---|"]
        for r in results:
            if r.correct:
                continue
            exp = r.case["expect"]
            text = r.answer.text.replace("|", "\\|").replace("\n", " ")[:160]
            lines.append(f"| {r.case['corpus']} | {r.case['q']} | {exp if isinstance(exp, str) else 'p. ' + str(exp['page'])} "
                         f"| {r.verdict} | {', '.join(r.missing_facts) or '—'} | {', '.join(r.unsupported) or '—'} | {text} |")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate retrieval on eval/rag_cases.json")
    parser.add_argument("--model", action="append", help="embedding model(s); default: both")
    parser.add_argument("--write", action="store_true", help=f"save {REPORT.name} in docs/")
    parser.add_argument("--answers", action="store_true", help="also evaluate full answers with the LLM(s) (step 5.6; needs Ollama)")
    parser.add_argument("--llm", action="append", help=f"Ollama model(s) for --answers; default: {', '.join(LLMS)}")
    args = parser.parse_args()
    from app.db.session import make_engine

    cases = json.loads(CASES.read_text())["cases"]
    s = get_settings()
    saved = (s.embedding_model, s.relevance_threshold, s.min_coverage, s.chroma_dir, s.chroma_mode, s.llm_model, s.llm_provider)
    engine = make_engine(test=True)
    with tempfile.TemporaryDirectory() as tmp, engine.connect() as connection:
        transaction = connection.begin()
        s.chroma_dir, s.chroma_mode = tmp, "embedded"  # a private, temporary index: never the real one
        try:
            db = Session(bind=connection, join_transaction_mode="create_savepoint")
            demo_user = db.scalar(select(User.id).where(User.email == DEMO_EMAIL))
            if demo_user is None:
                raise SystemExit("The demo seed is missing from clausewise_test: run `python -m scripts.seed --test --no-index` first.")
            sample_user, samples = add_samples(db)
            users = {"demo": demo_user, "samples": sample_user}
            results = [evaluate_model(db, m, users, samples, cases) for m in (args.model or MODELS)]
            runs: dict[str, list[AnswerResult]] = {}
            if args.answers:
                # the real configuration: chosen embedding model and gates, re-indexed (the loop above re-chunked)
                s.embedding_model, s.relevance_threshold, s.min_coverage = saved[:3]
                s.llm_provider = "ollama"
                vector_store._store.cache_clear()
                reindex(db)
                for llm_model in args.llm or LLMS:
                    runs[llm_model] = evaluate_answers(db, llm_model, users, samples, cases)
        finally:
            transaction.rollback()  # leave clausewise_test exactly as it was
            (s.embedding_model, s.relevance_threshold, s.min_coverage, s.chroma_dir, s.chroma_mode, s.llm_model,
             s.llm_provider) = saved
            vector_store._store.cache_clear()
    text = report(results, samples)
    if runs:
        text += "\n" + answers_report(runs)
    print(text)
    if args.write:
        REPORT.write_text(text + "\n")
        print(f"\nSaved {REPORT}")


if __name__ == "__main__":
    main()
