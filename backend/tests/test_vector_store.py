"""Step 5.2 — the vector store (app/rag/vector_store.py) and keeping it in step with MySQL."""

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import storage
from app.models import Document, DocumentChunk, User
from app.rag import vector_store
from app.rag.embeddings import get_embedder
from app.rag.vector_store import ChunkVector, collection_name, get_store
from tests.api.test_processing import run_worker_until_idle, upload_sample
from tests.factories import auth, make_user

PASSWORD = "Str0ng!Passw0rd"


def record(vector_id: str, embedding: list[float], *, user: int = 1, contract: int = 10, document: int = 100) -> ChunkVector:
    return ChunkVector(vector_id=vector_id, embedding=embedding, content=f"text of {vector_id}", user_id=user, contract_id=contract,
                       document_id=document, chunk_index=0, page_start=1, page_end=1)


# ---------- the store itself ----------


def test_collection_names_are_valid_and_one_per_model():
    assert collection_name("sentence-transformers/all-MiniLM-L6-v2") == "chunks-all-minilm-l6-v2"
    assert collection_name("BAAI/bge-small-en-v1.5") == "chunks-bge-small-en-v1.5"


def test_search_only_returns_the_users_own_chunks():
    store = get_store()
    store.upsert([record("mine", [1, 0, 0]), record("theirs", [1, 0, 0], user=2, contract=20, document=200),
                  record("mine-other-contract", [0.8, 0.6, 0], contract=11, document=101)])
    hits = store.search([1, 0, 0], user_id=1, contract_ids=None, top_k=10)
    assert [h.vector_id for h in hits] == ["mine", "mine-other-contract"]  # "theirs" is just as close, but not ours
    assert hits[0].similarity == pytest.approx(1.0) and hits[1].similarity == pytest.approx(0.8)
    assert [h.vector_id for h in store.search([1, 0, 0], user_id=1, contract_ids=[11], top_k=10)] == ["mine-other-contract"]
    assert store.search([1, 0, 0], user_id=1, contract_ids=[], top_k=10) == []  # an empty selection finds nothing
    assert store.search([1, 0, 0], user_id=3, contract_ids=None, top_k=10) == []


def test_replace_and_delete():
    store = get_store()
    store.upsert([record("old-1", [1, 0, 0]), record("old-2", [0, 1, 0]), record("other", [0, 0, 1], document=101)])
    store.replace_document(100, [record("new-1", [1, 0, 0])])
    assert store.count() == 2 and store.document_ids() == {100, 101}
    store.delete_documents([100])
    assert store.document_ids() == {101}
    store.upsert([record("u2", [1, 0, 0], user=2, document=300)])
    store.delete_user(1)
    assert store.document_ids() == {300}


def test_tests_use_a_temporary_folder(vector_store_dir: Path):
    get_store().upsert([record("x", [1, 0, 0])])
    assert vector_store.chroma_path() == vector_store_dir and vector_store_dir.exists()


def test_a_broken_index_never_blocks_deleting(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture):
    def broken():
        raise RuntimeError("index is corrupt")

    monkeypatch.setattr(vector_store, "get_store", broken)
    with caplog.at_level(logging.WARNING):
        vector_store.delete_documents_quietly([1, 2])
        vector_store.delete_user_quietly(7)
    assert "scripts.reindex" in caplog.text


# ---------- the worker writes vectors; deletes remove them ----------


@pytest.fixture(autouse=True)
def upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "uploads"
    folder.mkdir()
    monkeypatch.setattr(storage, "upload_root", lambda: folder)
    return folder


@pytest.fixture
def owner(db: Session) -> User:
    from app.core.security import hash_password

    return make_user(db, password_hash=hash_password(PASSWORD))


def test_worker_indexes_every_chunk(client: TestClient, db: Session, owner: User):
    body = upload_sample(client, owner, "rental-agreement.pdf")
    run_worker_until_idle(db)
    chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == body["document_id"])).all()
    stored = get_store().collection.get(where={"document_id": body["document_id"]}, include=["metadatas", "documents"])
    assert sorted(stored["ids"]) == sorted(c.vector_id for c in chunks) and len(chunks) == 5  # same ids in both stores
    meta = dict(zip(stored["ids"], stored["metadatas"], strict=True))
    for c in chunks:
        assert meta[c.vector_id] == {"user_id": owner.id, "contract_id": body["contract_id"], "document_id": c.document_id,
                                     "chunk_index": c.chunk_index, "page_start": c.page_start, "page_end": c.page_end}


def test_question_finds_the_right_passage(client: TestClient, db: Session, owner: User):
    upload_sample(client, owner, "rental-agreement.pdf")
    run_worker_until_idle(db)
    hits = get_store().search(get_embedder().embed_query("How much is the security deposit?"), user_id=owner.id,
                              contract_ids=None, top_k=3)
    best = db.scalar(select(DocumentChunk).where(DocumentChunk.vector_id == hits[0].vector_id))
    assert "security deposit of Rs. 1,50,000" in best.content


def test_reprocessing_replaces_the_vectors(client: TestClient, db: Session, owner: User):
    body = upload_sample(client, owner, "nda.pdf")
    run_worker_until_idle(db)
    document = db.get(Document, body["document_id"])
    document.status = "failed"
    db.commit()
    client.post(f"/api/v1/documents/{document.id}/reprocess", headers=auth(owner))
    run_worker_until_idle(db)
    assert len(get_store().collection.get(where={"document_id": document.id})["ids"]) == 4  # not 8


def test_deleting_a_document_contract_or_account_removes_its_vectors(client: TestClient, db: Session, owner: User):
    first = upload_sample(client, owner, "rental-agreement.pdf")
    version = client.post("/api/v1/documents/upload", headers=auth(owner), data={"contract_id": str(first["contract_id"])},
                          files={"file": ("v2.pdf", (Path(__file__).parents[1] / "samples" / "nda.pdf").read_bytes(), "application/pdf")})
    other = upload_sample(client, owner, "employment-offer.pdf")
    stranger = make_user(db)
    get_store().upsert([record("stranger", [1.0] * 384, user=stranger.id, document=999_999)])
    run_worker_until_idle(db)
    store = get_store()
    assert store.document_ids() >= {first["document_id"], version.json()["document_id"], other["document_id"]}

    assert client.delete(f"/api/v1/documents/{version.json()['document_id']}", headers=auth(owner)).status_code == 204
    assert version.json()["document_id"] not in store.document_ids()

    assert client.delete(f"/api/v1/contracts/{first['contract_id']}", headers=auth(owner)).status_code == 204
    assert first["document_id"] not in store.document_ids() and other["document_id"] in store.document_ids()

    response = client.request("DELETE", "/api/v1/users/me", headers=auth(owner), json={"confirm_email": owner.email, "password": PASSWORD})
    assert response.status_code == 204
    assert store.document_ids() == {999_999}  # only the stranger's vector is left


def test_an_unreachable_server_is_a_clear_error_not_a_crash(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture):
    """Step 8.2: the HTTP client checks the server when it is made; a refused connection → VectorStoreUnavailable."""
    import chromadb

    def refused(**kwargs):
        raise ValueError("Could not connect to a Chroma server. Are you sure it is running?")

    monkeypatch.setattr(chromadb, "HttpClient", refused)
    with pytest.raises(vector_store.VectorStoreUnavailable) as err:
        vector_store.make_client("server", host="localhost", port=8999)
    assert err.value.code == "VECTOR_STORE_UNAVAILABLE" and "unreachable" in caplog.text
