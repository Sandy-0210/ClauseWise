"""
Step 5.2 — rebuild the vector index (ChromaDB) from MySQL, the source of truth.

    .venv/bin/python -m scripts.reindex              index every processed document (missing chunks are made first)
    .venv/bin/python -m scripts.reindex --rechunk    also re-chunk every document from its stored pages (after changing
                                                     CHUNK_SIZE / CHUNK_OVERLAP)
    .venv/bin/python -m scripts.reindex --check      only report what is out of step, change nothing
    add --test to use clausewise_test

When to run it:
- after `scripts.seed` (demo documents have page text but no chunks or vectors) — the seed runs it for you;
- after changing EMBEDDING_MODEL (each model has its own collection, which starts empty);
- if the index folder was deleted, or a warning said vectors couldn't be deleted.

What it does:
1. Completed documents without chunks (or all of them with --rechunk) get chunks made from their
   stored page text — the cleaned text, so no PDF is needed.
2. Every chunk of every completed document is embedded and written to ChromaDB (replacing what was there).
3. Vectors of documents that no longer exist, or aren't completed, are removed.
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, field

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Contract, Document, DocumentChunk, DocumentPage
from app.models.enums import DocumentStatus
from app.processing.chunk import chunk_document
from app.processing.clean import CleanPage, mark_continuations
from app.rag.embeddings import get_embedder
from app.rag.vector_store import ChunkVector, get_store


@dataclass
class Report:
    documents: int = 0
    chunked: list[int] = field(default_factory=list)  # document ids that got (new) chunks
    vectors: int = 0
    removed: list[int] = field(default_factory=list)  # document ids whose leftover vectors were removed
    missing: list[int] = field(default_factory=list)  # --check: completed documents with fewer vectors than chunks
    seconds: float = 0.0


def chunks_from_pages(db: Session, document: Document) -> int:
    """Replace a document's chunks with new ones made from its stored (cleaned) pages."""
    pages = db.scalars(select(DocumentPage).where(DocumentPage.document_id == document.id).order_by(DocumentPage.page_number)).all()
    chunks = chunk_document(document.id, mark_continuations([CleanPage(p.page_number, p.text) for p in pages]))
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    db.add_all(DocumentChunk(document_id=document.id, chunk_index=c.chunk_index, page_start=c.page_start, page_end=c.page_end,
                             content=c.content, token_count=c.token_count, vector_id=c.vector_id) for c in chunks)
    return len(chunks)


def reindex(db: Session, *, rechunk: bool = False, check: bool = False, log=print) -> Report:
    started, report = time.monotonic(), Report()
    store, embedder = get_store(), (None if check else get_embedder())
    rows = db.execute(
        select(Document, Contract.user_id).join(Contract).where(Document.status == DocumentStatus.COMPLETED).order_by(Document.id)
    ).all()
    report.documents = len(rows)
    chunk_counts = dict(db.execute(select(DocumentChunk.document_id, func.count()).group_by(DocumentChunk.document_id)).all())
    keep = set()
    for document, user_id in rows:
        keep.add(document.id)
        if check:
            have = len(store.collection.get(where={"document_id": document.id})["ids"])
            if have < chunk_counts.get(document.id, 0) or not chunk_counts.get(document.id):
                report.missing.append(document.id)
            continue
        if rechunk or not chunk_counts.get(document.id):
            chunks_from_pages(db, document)
            db.commit()
            report.chunked.append(document.id)
        chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == document.id).order_by(DocumentChunk.chunk_index)).all()
        vectors = embedder.embed_documents([c.content for c in chunks])
        store.replace_document(document.id, [
            ChunkVector(vector_id=c.vector_id, embedding=v, content=c.content, user_id=user_id, contract_id=document.contract_id,
                        document_id=document.id, chunk_index=c.chunk_index, page_start=c.page_start, page_end=c.page_end)
            for c, v in zip(chunks, vectors, strict=True)
        ])
        report.vectors += len(chunks)
    report.removed = sorted(store.document_ids() - keep)
    if report.removed and not check:
        store.delete_documents(report.removed)
    report.seconds = time.monotonic() - started
    return report


def describe(report: Report, *, check: bool) -> str:
    if check:
        return (f"{report.documents} processed document(s). Without (all) vectors: {report.missing or 'none'}. "
                f"Leftover vectors of documents {report.removed or 'none'}.")
    return (f"Indexed {report.documents} document(s): {report.vectors} vector(s) written in {report.seconds:.1f} s"
            f"{f'; chunks made for {len(report.chunked)} document(s)' if report.chunked else ''}"
            f"{f'; leftover vectors of {len(report.removed)} document(s) removed' if report.removed else ''}.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Rebuild the ClauseWise vector index from MySQL.")
    parser.add_argument("--rechunk", action="store_true", help="make new chunks for every document from its stored pages")
    parser.add_argument("--check", action="store_true", help="only report, change nothing")
    parser.add_argument("--test", action="store_true", help="use clausewise_test instead of clausewise")
    args = parser.parse_args()
    from app.db.session import make_engine

    engine = make_engine(test=args.test)
    s = get_settings()
    print(f"Database {engine.url.database}, model {s.embedding_model}, index {s.chroma_dir}")
    with Session(engine) as db:
        report = reindex(db, rechunk=args.rechunk, check=args.check)
    print(describe(report, check=args.check))
    return 1 if args.check and (report.missing or report.removed) else 0


if __name__ == "__main__":
    sys.exit(main())
