"""Step 5.3 — retrieval (app/rag/retrieval.py): access control, gates and the right passages."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core import storage
from app.core.config import get_settings
from app.models import Document, DocumentChunk, User
from app.rag.embeddings import get_embedder
from app.rag.retrieval import Retrieval, Source, coverage, decide, key_terms, retrieve, scope_contract_ids, threshold_for
from tests.api.test_processing import run_worker_until_idle, upload_sample
from tests.factories import make_user


@pytest.fixture(autouse=True)
def upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "uploads"
    folder.mkdir()
    monkeypatch.setattr(storage, "upload_root", lambda: folder)
    return folder


@pytest.fixture
def owner(db: Session) -> User:
    return make_user(db)


def indexed(client: TestClient, db: Session, user: User, *names: str) -> dict[str, int]:
    """Upload and process sample contracts for a user → {name: contract id}."""
    ids = {name: upload_sample(client, user, f"{name}.pdf")["contract_id"] for name in names}
    run_worker_until_idle(db)
    return ids


# ---------- finding the right passage ----------


@pytest.mark.parametrize(("question", "page", "words"), [
    ("How much notice must I give to end the tenancy?", 2, "two (2) months' written notice"),
    ("What is the monthly rent?", 1, "Rs. 27,000"),
    ("What do I have to pay for painting when I move out?", 2, "Rs. 15,000"),
])
def test_finds_the_passage_that_answers(client: TestClient, db: Session, owner: User, question: str, page: int, words: str):
    indexed(client, db, owner, "rental-agreement")
    r = retrieve(db, owner.id, question)
    assert r.grounded and r.reason == "ok"
    best = r.sources[0]
    assert best.page_start <= page <= best.page_end and words in best.content
    assert best.contract_title == "Rental agreement" and best.file_name == "rental-agreement.pdf"
    assert [s.similarity for s in r.sources] == sorted((s.similarity for s in r.sources), reverse=True)
    assert len(r.sources) <= get_settings().retrieval_final_k


def test_off_topic_question_is_refused(client: TestClient, db: Session, owner: User):
    indexed(client, db, owner, "rental-agreement")
    r = retrieve(db, owner.id, "Who won the cricket match yesterday?")
    assert not r.grounded and r.sources == [] and r.reason in {"low_similarity", "low_coverage"}
    assert r.candidates  # found something, but rightly didn't trust it


def test_scope_limits_the_search(client: TestClient, db: Session, owner: User):
    ids = indexed(client, db, owner, "rental-agreement", "employment-offer")
    r = retrieve(db, owner.id, "How long is the probation period?", [ids["rental-agreement"]])
    assert all(s.contract_id == ids["rental-agreement"] for s in r.candidates)
    r = retrieve(db, owner.id, "How long is the probation period?", [ids["employment-offer"]])
    assert r.grounded and "probation for six (6) months" in r.sources[0].content


def test_no_processed_documents(db: Session, owner: User):
    assert retrieve(db, owner.id, "What is the rent?").reason == "no_documents"
    assert retrieve(db, owner.id, "What is the rent?", []).reason == "no_documents"


# ---------- access control ----------


def test_never_returns_another_users_passages(client: TestClient, db: Session, owner: User):
    """Two users with the SAME contract. Asking with the other user's contract id in the scope finds nothing."""
    mine = indexed(client, db, owner, "rental-agreement")["rental-agreement"]
    other = make_user(db)
    theirs = indexed(client, db, other, "rental-agreement")["rental-agreement"]
    r = retrieve(db, owner.id, "What is the monthly rent?")
    assert r.candidates and all(s.contract_id == mine for s in r.candidates)
    assert retrieve(db, owner.id, "What is the monthly rent?", [theirs]).reason == "no_documents"
    assert scope_contract_ids(db, owner.id, [mine, theirs]) == [mine]


def test_stale_vectors_are_ignored(client: TestClient, db: Session, owner: User):
    """A vector whose chunk is gone from MySQL (e.g. a failed delete) is never shown."""
    indexed(client, db, owner, "rental-agreement")
    document_id = db.scalar(select(Document.id).join(Document.contract).where(Document.contract.has(user_id=owner.id)))
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    db.commit()
    r = retrieve(db, owner.id, "What is the monthly rent?")
    assert r.candidates == [] and not r.grounded


# ---------- the gates ----------


def source(similarity: float, content: str = "The monthly rent is Rs. 27,000.") -> Source:
    return Source(1, 1, 1, "Lease", "lease.pdf", 1, 1, content, similarity)


def test_relevance_gate():
    r = decide(Retrieval("What is the rent?", candidates=[source(0.15), source(0.10)]), threshold=0.2, min_coverage=0.25, final_k=5)
    assert (r.grounded, r.reason, r.best_similarity) == (False, "low_similarity", 0.15)
    r = decide(Retrieval("What is the rent?", candidates=[source(0.6), source(0.5), source(0.1)]), threshold=0.2, min_coverage=0.25,
               final_k=1)
    assert r.grounded and [s.similarity for s in r.sources] == [0.6]  # final_k and the threshold both apply


def test_coverage_gate():
    r = decide(Retrieval("What is the CEO's bonus pension?", candidates=[source(0.5)]), threshold=0.2, min_coverage=0.5, final_k=5)
    assert (r.grounded, r.reason) == (False, "low_coverage") and r.coverage == 0.0


def test_key_terms_and_coverage():
    assert key_terms("Is there a non-compete clause in the NDA?") == ["non-compete", "nda"]  # hyphenated words stay whole
    assert key_terms("What are the renewals?") == ["renewal"]
    assert coverage("Is there a non-compete clause?", ["MUTUAL NON-DISCLOSURE AGREEMENT"]) == 0.0
    assert coverage("When is the rent due?", ["The monthly rent is due on the 5th."]) == 1.0
    assert coverage("What?", ["anything"]) == 1.0  # nothing to check


def test_threshold_per_model_and_override(monkeypatch: pytest.MonkeyPatch):
    s = get_settings()
    assert threshold_for(s) == 0.20  # all-MiniLM-L6-v2, from the evaluation
    monkeypatch.setattr(s, "embedding_model", "BAAI/bge-small-en-v1.5")
    assert threshold_for(s) == 0.55
    monkeypatch.setattr(s, "relevance_threshold", 0.42)
    assert threshold_for(s) == 0.42


def test_changing_the_model_setting_changes_the_model(monkeypatch: pytest.MonkeyPatch):
    """Regression: get_embedder() used to stay on the first model (cached under the key None)."""
    first = get_embedder()
    monkeypatch.setattr(get_settings(), "embedding_model", "BAAI/bge-small-en-v1.5")
    try:
        assert get_embedder().model_name == "BAAI/bge-small-en-v1.5" != first.model_name
    except OSError:
        pytest.skip("bge-small-en-v1.5 is not downloaded")
