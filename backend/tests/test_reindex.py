"""Step 5.2 — scripts/reindex.py: rebuild chunks and vectors from MySQL."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import DocumentChunk, DocumentPage, User
from app.rag.vector_store import ChunkVector, get_store
from scripts.reindex import describe, reindex
from tests.factories import make_contract, make_document, make_user

LEASE_PAGES = [
    "OFFICE LEASE\nThe monthly rent is Rs. 45,000, payable on the 5th of each month. The rent for the remaining months shall be",
    "deducted from the deposit.\n2. NOTICE\nEither party may end this lease with three (3) months' written notice.",
]


def seeded_document(db: Session, user: User):
    """Like a demo document from the seed: completed, with page text but no chunks."""
    document = make_document(db, make_contract(db, user), pages=0)
    db.add_all(DocumentPage(document_id=document.id, page_number=n, text=t, char_count=len(t))
               for n, t in enumerate(LEASE_PAGES, 1))
    db.commit()
    return document


def own_rows(db: Session, document_id: int) -> list[DocumentChunk]:
    return db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == document_id).order_by(DocumentChunk.chunk_index)).all()


def test_missing_chunks_and_vectors_are_built_from_stored_pages(db: Session):
    document = seeded_document(db, make_user(db))
    report = reindex(db)
    (chunk,) = own_rows(db, document.id)
    assert document.id in report.chunked
    assert "shall be deducted from the deposit." in chunk.content  # the page-break sentence joined again, without the PDF
    assert (chunk.page_start, chunk.page_end) == (1, 2)
    stored = get_store().collection.get(where={"document_id": document.id})
    assert stored["ids"] == [chunk.vector_id]


def test_existing_chunks_are_kept_unless_rechunk(db: Session):
    document = seeded_document(db, make_user(db))
    reindex(db)
    first_id = own_rows(db, document.id)[0].id
    reindex(db)
    assert own_rows(db, document.id)[0].id == first_id  # same row: not re-chunked
    reindex(db, rechunk=True)
    assert own_rows(db, document.id)[0].id != first_id  # made again


def test_leftover_vectors_are_removed_and_check_reports_them(db: Session):
    seeded_document(db, make_user(db))
    get_store().upsert([ChunkVector("ghost", [1.0] * 384, "gone", 1, 1, 987_654, 0, 1, 1)])
    check = reindex(db, check=True)
    assert 987_654 in check.removed and check.missing  # nothing changed yet
    assert get_store().document_ids() >= {987_654}
    reindex(db)
    assert 987_654 not in get_store().document_ids()
    after = reindex(db, check=True)
    assert after.missing == [] and after.removed == []
    assert "in step" not in describe(after, check=True) and "none" in describe(after, check=True)


def test_counts_match_after_reindex(db: Session):
    seeded_document(db, make_user(db))
    report = reindex(db)
    mysql = db.scalar(select(func.count()).select_from(DocumentChunk))
    assert report.vectors == mysql == get_store().count()
