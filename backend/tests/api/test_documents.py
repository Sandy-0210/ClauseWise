"""Step 3.6: file uploads and documents. Every test gets its own temporary upload folder."""

import hashlib
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import storage
from app.core.config import get_settings
from app.core.storage import pdf_bytes_for_tests
from app.models import ActivityLog, Contract, Document, DocumentPage, ProcessingJob, User
from tests.factories import auth, make_contract, make_document, make_user

URL = "/api/v1/documents"


@pytest.fixture(autouse=True)
def upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "uploads"
    folder.mkdir()
    monkeypatch.setattr(storage, "upload_root", lambda: folder)
    return folder


@pytest.fixture
def owner(db: Session) -> User:
    return make_user(db)


def upload(client: TestClient, user: User, data: bytes | None = None, name: str = "Office_lease-2026.pdf", **fields):
    files = {"file": (name, data if data is not None else pdf_bytes_for_tests(3), "application/pdf")}
    return client.post(f"{URL}/upload", files=files, data={k: str(v) for k, v in fields.items()}, headers=auth(user))


def stored(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


# ---------- upload ----------


def test_upload_creates_contract_document_and_job(client: TestClient, db: Session, owner: User, upload_dir: Path):
    data = pdf_bytes_for_tests(3)
    response = upload(client, owner, data, counterparty="Mr. Rao")
    assert response.status_code == 202
    body = response.json()
    assert body["new_contract"] is True and body["status"] == "uploaded"

    contract = db.get(Contract, body["contract_id"])
    assert contract.title == "Office lease 2026"  # from the file name
    assert (contract.contract_type, contract.status, contract.counterparty) == ("rental", "processing", "Mr. Rao")
    document = db.get(Document, body["document_id"])
    assert (document.original_filename, document.page_count, document.file_size_bytes) == ("Office_lease-2026.pdf", 3, len(data))
    assert document.sha256_hash == hashlib.sha256(data).hexdigest()
    assert db.get(ProcessingJob, body["job_id"]).status == "queued"
    assert db.scalar(select(ActivityLog.action).where(ActivityLog.user_id == owner.id)) == "uploaded"

    assert stored(upload_dir) == [document.stored_filename]  # random name, not the user's
    assert (upload_dir / document.stored_filename).read_bytes() == data
    assert (upload_dir / document.stored_filename).stat().st_mode & 0o777 == 0o600  # private file


def test_upload_with_explicit_title_and_type(client: TestClient, db: Session, owner: User):
    body = upload(client, owner, name="scan001.pdf", title="Shop Lease", contract_type="partnership").json()
    contract = db.get(Contract, body["contract_id"])
    assert (contract.title, contract.contract_type) == ("Shop Lease", "partnership")


def test_upload_new_version(client: TestClient, db: Session, owner: User):
    contract = make_contract(db, owner)
    body = upload(client, owner, contract_id=contract.id).json()
    assert body["contract_id"] == contract.id and body["new_contract"] is False


@pytest.mark.parametrize(
    ("data", "status", "code"),
    [
        (pdf_bytes_for_tests(1, password="1234"), 400, "PDF_PASSWORD_PROTECTED"),
        (b"MZ\x90\x00" + b"\x00" * 500, 400, "NOT_A_PDF"),  # an .exe with a .pdf name
        (b"<html><script>alert(1)</script></html>", 400, "NOT_A_PDF"),
        (b"%PDF-1.7\n" + b"garbage" * 100, 400, "PDF_DAMAGED"),
        (b"", 400, "EMPTY_FILE"),
    ],
)
def test_bad_files_are_refused_and_nothing_is_kept(client: TestClient, db: Session, owner: User, upload_dir: Path,
                                                  data: bytes, status: int, code: str):
    response = upload(client, owner, data)
    assert response.status_code == status and response.json()["error"]["code"] == code
    assert stored(upload_dir) == []  # not even a temporary file
    assert db.scalar(select(Contract).where(Contract.user_id == owner.id)) is None  # no empty contract either


def test_too_large(client: TestClient, owner: User, upload_dir: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(storage, "max_bytes", lambda: 1000)  # a 1 KB limit keeps the test fast
    response = upload(client, owner, b"%PDF-1.7\n" + b"0" * 5000)
    assert response.status_code == 413 and response.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert stored(upload_dir) == []


def test_too_many_pages(client: TestClient, owner: User, upload_dir: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(get_settings(), "max_pdf_pages", 2)
    response = upload(client, owner, pdf_bytes_for_tests(pages=3))
    assert response.status_code == 400 and response.json()["error"]["code"] == "PDF_TOO_MANY_PAGES"
    assert "limit is 2" in response.json()["error"]["message"]
    assert stored(upload_dir) == []


def test_size_guard_rejects_by_content_length_before_reading(client: TestClient, owner: User):
    huge = str(storage.max_bytes() + 5 * 1024 * 1024)
    headers = {**auth(owner), "Content-Length": huge, "Content-Type": "multipart/form-data; boundary=x"}
    response = client.post(f"{URL}/upload", headers=headers, content=b"--x--")
    assert response.status_code == 413


def test_duplicates_are_per_user(client: TestClient, db: Session, owner: User, upload_dir: Path):
    data = pdf_bytes_for_tests(2)
    first = upload(client, owner, data).json()
    again = upload(client, owner, data, name="copy.pdf")
    assert again.status_code == 409
    assert again.json()["error"]["details"]["document_id"] == first["document_id"]
    assert len(stored(upload_dir)) == 1  # the duplicate's file was removed again
    assert upload(client, make_user(db), data).status_code == 202  # someone else may upload the same file


def test_cant_add_a_version_to_someone_elses_or_an_archived_contract(client: TestClient, db: Session, owner: User):
    theirs = make_contract(db, make_user(db))
    archived = make_contract(db, owner, status="archived")
    for contract in (theirs, archived):
        assert upload(client, owner, contract_id=contract.id).status_code == 404


def test_file_name_is_kept_only_as_text(client: TestClient, db: Session, owner: User, upload_dir: Path):
    body = upload(client, owner, name="../../app/main.py.pdf").json()
    document = db.get(Document, body["document_id"])
    assert document.original_filename == "main.py.pdf"  # path parts dropped
    assert stored(upload_dir) == [document.stored_filename] and document.stored_filename.endswith(".pdf")


@pytest.mark.parametrize("fields", [{}, {"contract_type": "lease"}, {"contract_id": "abc"}])
def test_form_validation(client: TestClient, owner: User, fields: dict):
    if not fields:
        response = client.post(f"{URL}/upload", data={"title": "x"}, headers=auth(owner))  # no file
    else:
        response = upload(client, owner, **fields)
    assert response.status_code == 422


def test_upload_requires_sign_in(client: TestClient):
    files = {"file": ("a.pdf", pdf_bytes_for_tests(1), "application/pdf")}
    assert client.post(f"{URL}/upload", files=files).status_code == 401


# ---------- read ----------


def test_status_metadata_and_file_download(client: TestClient, owner: User):
    data = pdf_bytes_for_tests(2)
    doc_id = upload(client, owner, data, name="Rent agreement – Flat 3.pdf").json()["document_id"]
    status = client.get(f"{URL}/{doc_id}/status", headers=auth(owner)).json()
    assert (status["status"], status["job_status"], status["progress"]) == ("uploaded", "queued", 0)
    assert client.get(f"{URL}/{doc_id}", headers=auth(owner)).json()["is_only_document"] is True

    file = client.get(f"{URL}/{doc_id}/file", headers=auth(owner))
    assert file.status_code == 200 and file.content == data
    assert file.headers["content-type"] == "application/pdf"
    assert file.headers["content-disposition"] == "inline; filename*=UTF-8''Rent%20agreement%20%E2%80%93%20Flat%203.pdf"
    assert file.headers["x-content-type-options"] == "nosniff" and "no-store" in file.headers["cache-control"]


def test_page_text(client: TestClient, db: Session, owner: User):
    document = make_document(db, make_contract(db, owner), pages=2)  # has extracted text
    body = client.get(f"{URL}/{document.id}/pages/2", headers=auth(owner)).json()
    assert (body["page_number"], body["page_count"], body["text"]) == (2, 2, "Page 2 text")
    assert client.get(f"{URL}/{document.id}/pages/3", headers=auth(owner)).status_code == 404
    db.query(DocumentPage).filter(DocumentPage.document_id == document.id, DocumentPage.page_number == 1).delete()
    assert client.get(f"{URL}/{document.id}/pages/1", headers=auth(owner)).json()["error"]["code"] == "TEXT_NOT_READY"


def test_missing_file_on_disk_is_a_clear_404(client: TestClient, db: Session, owner: User):
    document = make_document(db, make_contract(db, owner))  # seed-style: no real PDF
    assert client.get(f"{URL}/{document.id}/file", headers=auth(owner)).json()["error"]["code"] == "FILE_NOT_AVAILABLE"


def test_list_tabs_search_and_sort(client: TestClient, db: Session, owner: User):
    upload(client, owner, pdf_bytes_for_tests(1), name="zebra.pdf")
    upload(client, owner, pdf_bytes_for_tests(5), name="alpha.pdf")
    done = make_document(db, make_contract(db, owner, title="Old NDA"))
    failed = make_document(db, make_contract(db, owner))
    failed.status = "failed"
    db.flush()
    body = client.get(URL, headers=auth(owner)).json()
    assert body["status_counts"] == {"all": 4, "completed": 1, "processing": 2, "failed": 1}
    processing = client.get(f"{URL}?status=processing&sort_by=name&order=asc", headers=auth(owner)).json()["items"]
    assert [d["original_filename"] for d in processing] == ["alpha.pdf", "zebra.pdf"]
    assert [d["id"] for d in client.get(f"{URL}?search=old%20nda", headers=auth(owner)).json()["items"]] == [done.id]
    assert client.get(f"{URL}?status=failed", headers=auth(owner)).json()["items"][0]["id"] == failed.id


def test_documents_are_private(client: TestClient, db: Session, owner: User):
    doc_id = upload(client, owner).json()["document_id"]
    stranger = make_user(db)
    for path in ("", "/status", "/file", "/pages/1"):
        assert client.get(f"{URL}/{doc_id}{path}", headers=auth(stranger)).status_code == 404, path
    assert client.delete(f"{URL}/{doc_id}", headers=auth(stranger)).status_code == 404
    assert client.get(URL, headers=auth(stranger)).json()["total"] == 0


# ---------- reprocess & delete ----------


def test_reprocess_only_failed_documents(client: TestClient, db: Session, owner: User):
    body = upload(client, owner).json()
    assert client.post(f"{URL}/{body['document_id']}/reprocess", headers=auth(owner)).status_code == 409
    document = db.get(Document, body["document_id"])
    document.status, document.error_message = "failed", "Couldn't read page 2"
    db.flush()
    again = client.post(f"{URL}/{document.id}/reprocess", headers=auth(owner))
    assert again.status_code == 202 and again.json()["job_id"] != body["job_id"]
    db.refresh(document)
    assert (document.status, document.error_message) == ("uploaded", None)


def test_delete_rules_and_files(client: TestClient, db: Session, owner: User, upload_dir: Path):
    first = upload(client, owner, pdf_bytes_for_tests(1)).json()
    second = upload(client, owner, pdf_bytes_for_tests(2), contract_id=first["contract_id"]).json()
    assert len(stored(upload_dir)) == 2

    assert client.delete(f"{URL}/{second['document_id']}", headers=auth(owner)).status_code == 204
    assert len(stored(upload_dir)) == 1  # the file went with the row
    only = client.delete(f"{URL}/{first['document_id']}", headers=auth(owner))
    assert only.status_code == 409 and only.json()["error"]["code"] == "ONLY_DOCUMENT"


def test_deleting_a_failed_first_upload_removes_its_draft_contract(client: TestClient, db: Session, owner: User, upload_dir: Path):
    body = upload(client, owner).json()
    document = db.get(Document, body["document_id"])
    document.status = "failed"
    db.flush()
    assert client.delete(f"{URL}/{document.id}", headers=auth(owner)).status_code == 204
    db.expire_all()
    assert db.get(Contract, body["contract_id"]) is None and stored(upload_dir) == []


def test_deleting_contracts_and_accounts_deletes_their_files(client: TestClient, db: Session, upload_dir: Path):
    client.post("/api/v1/auth/register", json={"full_name": "File Owner", "email": "file.owner@example.com", "password": "Contract2026"})
    user = db.scalar(select(User).where(User.email == "file.owner@example.com"))
    a = upload(client, user, pdf_bytes_for_tests(1)).json()
    upload(client, user, pdf_bytes_for_tests(2))
    assert len(stored(upload_dir)) == 2
    assert client.delete(f"/api/v1/contracts/{a['contract_id']}", headers=auth(user)).status_code == 204
    assert len(stored(upload_dir)) == 1
    deletion = {"confirm_email": "file.owner@example.com", "password": "Contract2026"}
    assert client.request("DELETE", "/api/v1/users/me", json=deletion, headers=auth(user)).status_code == 204
    assert stored(upload_dir) == []


def test_storage_refuses_names_it_did_not_generate():
    for bad in ("../../etc/passwd", "x.pdf.exe", "ABC.pdf", "a" * 32 + ".exe"):
        with pytest.raises(ValueError):
            storage.path_for(bad)


def test_stored_pdf_helper_round_trip(upload_dir: Path):
    result = storage.save_pdf(io.BytesIO(pdf_bytes_for_tests(4)))
    assert result.page_count == 4 and stored(upload_dir) == [result.stored_filename]


# ---------- step 8.2: the remaining storage paths ----------


def test_a_pdf_with_no_pages_is_refused(client: TestClient, owner: User, upload_dir: Path):
    from pypdf import PdfWriter

    buffer = io.BytesIO()
    PdfWriter().write(buffer)
    response = upload(client, owner, buffer.getvalue())
    assert response.status_code == 400 and response.json()["error"]["code"] == "PDF_NO_PAGES"
    assert stored(upload_dir) == []


def test_a_file_that_cant_be_deleted_is_logged_and_the_rest_still_go(upload_dir: Path, caplog: pytest.LogCaptureFixture):
    stuck, normal = "a" * 32 + ".pdf", "b" * 32 + ".pdf"
    (upload_dir / stuck).mkdir()  # unlink() fails on a folder, like a file the OS won't let go of
    (upload_dir / normal).write_bytes(b"%PDF-1.7")
    storage.delete_files([stuck, normal, "../../etc/passwd"])  # the last: a name we never generate
    assert stored(upload_dir) == [stuck]
    assert caplog.text.count("Could not delete stored file") == 2
