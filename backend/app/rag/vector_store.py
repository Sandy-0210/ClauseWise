"""
Step 5.2 — the vector store: ChromaDB, holding one vector per chunk.

- Server mode (default, decision D7): a ChromaDB server owns the files (storage/chroma) and the API,
  the worker and the scripts talk to it over HTTP. Embedded mode (the files opened directly) is only
  safe for ONE process — tests and the evaluation use it with a temporary folder. Step 5.5 found the
  API's embedded copy going stale while the worker wrote ("Error finding id").

- MySQL `document_chunks` is the SOURCE OF TRUTH (text, pages, ownership). ChromaDB is an index
  that can always be rebuilt from it (`python -m scripts.reindex`). The two are linked by
  `vector_id`, used as the Chroma record id.
- One collection per embedding model (`chunks-<model>`): vectors of different models can't be
  compared, so switching EMBEDDING_MODEL simply uses a new, empty collection until re-indexed.
- Every record carries user_id / contract_id / document_id / pages as metadata. Searches MUST
  filter on user_id (and the chat's contracts); retrieval (5.3) then double-checks each hit
  against MySQL, so a stale vector can never show someone a passage they don't own.
- Distance is cosine distance = 1 − cosine similarity.
- ChromaDB isn't part of MySQL's transactions. Order of work: vectors are written BEFORE the
  MySQL commit (a failed commit leaves vectors that the retry overwrites and retrieval ignores),
  and deleted AFTER it (like uploaded files) — failures there are logged, never raised.
- Telemetry is switched off: nothing about the user's contracts leaves the machine.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.core.config import BACKEND_DIR, get_settings

logger = logging.getLogger(__name__)


@dataclass
class ChunkVector:
    vector_id: str
    embedding: list[float]
    content: str
    user_id: int
    contract_id: int
    document_id: int
    chunk_index: int
    page_start: int
    page_end: int


@dataclass
class Hit:
    vector_id: str
    similarity: float  # 1 − cosine distance
    metadata: dict


def collection_name(model_name: str) -> str:
    """'sentence-transformers/all-MiniLM-L6-v2' → 'chunks-all-minilm-l6-v2' (Chroma: 3–512 chars of [a-zA-Z0-9._-])."""
    slug = re.sub(r"[^a-z0-9._-]+", "-", model_name.split("/")[-1].lower()).strip("-._")
    return f"chunks-{slug}"[:500]


def chroma_path() -> Path:
    path = Path(get_settings().chroma_dir)
    return path if path.is_absolute() else BACKEND_DIR / path


class VectorStoreUnavailable(Exception):
    """The ChromaDB server can't be reached."""

    code = "VECTOR_STORE_UNAVAILABLE"
    message = "The search index isn't running. Start it: `cd backend && .venv/bin/chroma run --path storage/chroma --port 8001`."


def make_client(mode: str, path: Path | None = None, host: str = "localhost", port: int = 8001):
    import chromadb  # imported here: the API only needs it when RAG is used
    from chromadb.config import Settings as ChromaSettings

    settings = ChromaSettings(anonymized_telemetry=False)
    if mode == "embedded":
        path.mkdir(parents=True, exist_ok=True)
        return chromadb.PersistentClient(path=str(path), settings=settings)
    try:
        return chromadb.HttpClient(host=host, port=port, settings=settings)
    except Exception as exc:  # connection refused, wrong port…
        logger.warning("ChromaDB server at %s:%s is unreachable: %s", host, port, exc)
        raise VectorStoreUnavailable() from None


class VectorStore:
    def __init__(self, client, model_name: str):
        self.client = client
        self.collection = self.client.get_or_create_collection(
            collection_name(model_name),
            configuration={"hnsw": {"space": "cosine"}},
            embedding_function=None,  # we always pass our own vectors (app/rag/embeddings.py)
            metadata={"embedding_model": model_name},
        )

    def count(self) -> int:
        return self.collection.count()

    def upsert(self, records: list[ChunkVector]) -> None:
        if not records:
            return
        self.collection.upsert(
            ids=[r.vector_id for r in records],
            embeddings=[r.embedding for r in records],
            documents=[r.content for r in records],
            metadatas=[{"user_id": r.user_id, "contract_id": r.contract_id, "document_id": r.document_id,
                        "chunk_index": r.chunk_index, "page_start": r.page_start, "page_end": r.page_end} for r in records],
        )

    def delete_documents(self, document_ids: Iterable[int]) -> None:
        ids = list(document_ids)
        if ids:
            self.collection.delete(where={"document_id": {"$in": ids}})

    def delete_user(self, user_id: int) -> None:
        self.collection.delete(where={"user_id": user_id})

    def replace_document(self, document_id: int, records: list[ChunkVector]) -> None:
        """A (re)processed document: its old vectors go, the new ones come."""
        self.delete_documents([document_id])
        self.upsert(records)

    def search(self, embedding: list[float], *, user_id: int, contract_ids: list[int] | None, top_k: int) -> list[Hit]:
        """Nearest chunks of THIS user (optionally only these contracts), most similar first."""
        if contract_ids is not None and not contract_ids:
            return []
        where: dict = {"user_id": user_id}
        if contract_ids is not None:
            where = {"$and": [{"user_id": user_id}, {"contract_id": {"$in": list(contract_ids)}}]}
        result = self.collection.query(query_embeddings=[embedding], n_results=top_k, where=where,
                                       include=["distances", "metadatas"])
        return [Hit(vector_id=i, similarity=1 - d, metadata=m)
                for i, d, m in zip(result["ids"][0], result["distances"][0], result["metadatas"][0], strict=True)]

    def document_ids(self) -> set[int]:
        """Every document that has vectors (used by the re-index script to find leftovers)."""
        return {m["document_id"] for m in self.collection.get(include=["metadatas"])["metadatas"]}


@lru_cache(maxsize=4)
def _store(mode: str, where: str, model_name: str) -> VectorStore:
    if mode == "embedded":
        return VectorStore(make_client("embedded", Path(where)), model_name)
    host, port = where.rsplit(":", 1)
    return VectorStore(make_client("server", host=host, port=int(port)), model_name)


def get_store() -> VectorStore:
    """The store for the current settings (one client per mode, location and model)."""
    s = get_settings()
    where = str(chroma_path()) if s.chroma_mode == "embedded" else f"{s.chroma_host}:{s.chroma_port}"
    return _store(s.chroma_mode, where, s.embedding_model)


def delete_documents_quietly(document_ids: Iterable[int]) -> None:
    """After a MySQL delete: remove the vectors too, but never fail the request over it."""
    ids = list(document_ids)
    if ids:
        _quietly(lambda: get_store().delete_documents(ids), f"documents {ids}")


def delete_user_quietly(user_id: int) -> None:
    _quietly(lambda: get_store().delete_user(user_id), f"user {user_id}")


def _quietly(action, what: str) -> None:
    try:
        action()
    except Exception:  # a broken index must not block deleting data; `scripts.reindex` removes leftovers later
        logger.warning("Could not delete the vectors of %s; run `python -m scripts.reindex` to clean up", what, exc_info=True)
