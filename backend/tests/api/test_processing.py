"""
Step 4.6 — the whole flow through the API: upload → worker → status, page text, chunks, reprocess.

The worker runs in-process here (claim_next_job + process_job on the test session), so the test
needs no second process and still rolls back completely.
"""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import storage
from app.models import Contract, Document, User
from app.workers.processor import claim_next_job, process_job
from tests.factories import auth, make_user
from tests.test_worker import in_process, settings

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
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


def upload_sample(client: TestClient, user: User, name: str) -> dict:
    data = (SAMPLES / name).read_bytes()
    response = client.post(f"{URL}/upload", files={"file": (name, data, "application/pdf")}, headers=auth(user))
    assert response.status_code == 202, response.text
    return response.json()


def run_worker_until_idle(db: Session) -> int:
    done = 0
    while (job_id := claim_next_job(db, "api-test:1")) is not None:
        process_job(db, job_id, "api-test:1", settings(), in_process)
        done += 1
    db.expire_all()
    return done


def get(client: TestClient, user: User, path: str, **params):
    return client.get(f"{URL}{path}", headers=auth(user), params=params)


def test_upload_is_processed_end_to_end(client: TestClient, db: Session, owner: User):
    body = upload_sample(client, owner, "rental-agreement.pdf")
    doc_id = body["document_id"]

    before = get(client, owner, f"/{doc_id}/status").json()
    assert (before["status"], before["job_status"], before["progress"], before["chunk_count"]) == ("uploaded", "queued", 0, 0)
    assert get(client, owner, f"/{doc_id}/pages/1").json()["error"]["code"] == "TEXT_NOT_READY"
    assert get(client, owner, f"/{doc_id}/chunks").json()["error"]["code"] == "TEXT_NOT_READY"

    assert run_worker_until_idle(db) == 1

    after = get(client, owner, f"/{doc_id}/status").json()
    assert after == {"document_id": doc_id, "contract_id": body["contract_id"], "status": "completed", "job_status": "completed",
                     "stage": "analyzing", "progress": 100, "error_message": None, "page_count": 2, "chunk_count": 5}
    page = get(client, owner, f"/{doc_id}/pages/2").json()
    assert page["text"].startswith("deducted from the security deposit.\n8. INSPECTION") and page["ocr_used"] is False
    row = get(client, owner, f"/{doc_id}").json()
    assert row["status"] == "completed" and row["processed_at"].endswith("Z") and row["is_scanned"] is False
    assert db.get(Contract, body["contract_id"]).status == "active"  # no longer "processing"


def test_chunks_endpoint(client: TestClient, db: Session, owner: User):
    doc_id = upload_sample(client, owner, "rental-agreement.pdf")["document_id"]
    run_worker_until_idle(db)

    everything = get(client, owner, f"/{doc_id}/chunks").json()
    assert (everything["total"], everything["total_pages"], len(everything["items"])) == (5, 1, 5)
    first = everything["items"][0]
    assert set(first) == {"chunk_index", "page_start", "page_end", "content", "char_count", "token_count"}  # no internal ids
    assert first["content"].startswith("RESIDENTIAL RENTAL AGREEMENT") and first["char_count"] == len(first["content"]) <= 900
    assert [(c["page_start"], c["page_end"]) for c in everything["items"]] == [(1, 1), (1, 1), (1, 2), (1, 2), (2, 2)]

    second_page = get(client, owner, f"/{doc_id}/chunks", page=2, page_size=2).json()
    assert [c["chunk_index"] for c in second_page["items"]] == [2, 3] and second_page["total_pages"] == 3
    assert get(client, owner, f"/{doc_id}/chunks", page=99, page_size=2).json()["page"] == 3  # clamped to the last page
    assert get(client, owner, f"/{doc_id}/chunks", page_size=101).status_code == 422


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is not installed")
def test_scanned_upload_reports_ocr(client: TestClient, db: Session, owner: User):
    doc_id = upload_sample(client, owner, "service-agreement-mixed.pdf")["document_id"]
    run_worker_until_idle(db)
    assert get(client, owner, f"/{doc_id}").json()["is_scanned"] is True
    assert get(client, owner, f"/{doc_id}/pages/1").json()["ocr_used"] is False
    page2 = get(client, owner, f"/{doc_id}/pages/2").json()
    assert page2["ocr_used"] is True and "ANNEXURE A" in page2["text"]
    assert page2["ocr_confidence"] > 85  # a clean scan; typed page 1 has none
    assert get(client, owner, f"/{doc_id}/pages/1").json()["ocr_confidence"] is None


def test_failed_processing_then_try_again(client: TestClient, db: Session, owner: User, upload_dir: Path):
    body = upload_sample(client, owner, "nda.pdf")
    doc_id = body["document_id"]
    stored = upload_dir / db.get(Document, doc_id).stored_filename
    saved = stored.read_bytes()
    stored.unlink()  # the file vanishes before the worker gets to it

    run_worker_until_idle(db)
    failed = get(client, owner, f"/{doc_id}/status").json()
    assert (failed["status"], failed["job_status"]) == ("failed", "failed")
    assert failed["error_message"].startswith("The original PDF is missing")
    assert get(client, owner, f"/{doc_id}/chunks").json()["error"]["code"] == "PROCESSING_FAILED"
    assert db.get(Contract, body["contract_id"]).status == "draft"
    listed = client.get(URL, headers=auth(owner), params={"status": "failed"}).json()
    assert [d["id"] for d in listed["items"]] == [doc_id]

    stored.write_bytes(saved)  # the file is back
    retry = client.post(f"{URL}/{doc_id}/reprocess", headers=auth(owner))
    assert retry.status_code == 202 and retry.json()["job_id"] != body["job_id"]
    assert db.get(Contract, body["contract_id"]).status == "processing"
    run_worker_until_idle(db)
    done = get(client, owner, f"/{doc_id}/status").json()
    assert (done["status"], done["error_message"], done["chunk_count"]) == ("completed", None, 4)
    assert db.get(Contract, body["contract_id"]).status == "active"


def test_other_users_cannot_read_chunks(client: TestClient, db: Session, owner: User):
    doc_id = upload_sample(client, owner, "nda.pdf")["document_id"]
    run_worker_until_idle(db)
    stranger = make_user(db)
    response = get(client, stranger, f"/{doc_id}/chunks")
    assert response.status_code == 404 and response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"
    assert client.get(f"{URL}/{doc_id}/chunks").status_code == 401


def upload_version(client: TestClient, user: User, name: str, contract_id: int) -> dict:
    data = (SAMPLES / name).read_bytes()
    response = client.post(f"{URL}/upload", files={"file": (name, data, "application/pdf")}, data={"contract_id": contract_id},
                           headers=auth(user))
    assert response.status_code == 202, response.text
    return response.json()


def risks_of(client: TestClient, user: User, contract_id: int) -> set[str]:
    return {r["title"] for r in client.get(f"/api/v1/contracts/{contract_id}", headers=auth(user)).json()["risks"]}


def test_deleting_the_latest_version_rebuilds_the_analysis(client: TestClient, db: Session, owner: User):
    """Found live in 6.8: after deleting the newest version, the contract kept that version's risks, payments and score."""
    first = upload_sample(client, owner, "rental-agreement.pdf")
    run_worker_until_idle(db)
    rental_risks = risks_of(client, owner, first["contract_id"])
    newer = upload_version(client, owner, "service-agreement-mixed.pdf", first["contract_id"])
    run_worker_until_idle(db)
    assert "Renews automatically" in risks_of(client, owner, first["contract_id"])  # the newest version's analysis

    assert client.delete(f"{URL}/{newer['document_id']}", headers=auth(owner)).status_code == 204
    assert get(client, owner, f"/{first['document_id']}/status").json()["status"] == "uploaded"  # queued to be analysed again
    assert run_worker_until_idle(db) == 1
    assert risks_of(client, owner, first["contract_id"]) == rental_risks
    assert db.get(Contract, first["contract_id"]).risk_score == 62


def test_deleting_an_older_version_keeps_the_analysis(client: TestClient, db: Session, owner: User):
    first = upload_sample(client, owner, "rental-agreement.pdf")
    run_worker_until_idle(db)
    upload_version(client, owner, "service-agreement-mixed.pdf", first["contract_id"])
    run_worker_until_idle(db)
    before = risks_of(client, owner, first["contract_id"])
    assert client.delete(f"{URL}/{first['document_id']}", headers=auth(owner)).status_code == 204
    assert run_worker_until_idle(db) == 0 and risks_of(client, owner, first["contract_id"]) == before


def test_deleting_the_only_analysed_version_clears_the_analysis(client: TestClient, db: Session, owner: User, upload_dir: Path):
    first = upload_sample(client, owner, "rental-agreement.pdf")
    run_worker_until_idle(db)
    broken = upload_version(client, owner, "service-agreement-mixed.pdf", first["contract_id"])
    (upload_dir / db.get(Document, broken["document_id"]).stored_filename).unlink()
    run_worker_until_idle(db)  # the new version fails
    assert client.delete(f"{URL}/{first['document_id']}", headers=auth(owner)).status_code == 204
    db.expire_all()
    contract = db.get(Contract, first["contract_id"])
    assert (contract.risk_score, contract.executive_summary, risks_of(client, owner, contract.id)) == (None, None, set())


def test_versions_finished_in_the_same_second_are_told_apart_by_id(client: TestClient, db: Session, owner: User):
    """Found in 7.7: MySQL keeps whole seconds, so this case made the test above fail about once in five runs."""
    first = upload_sample(client, owner, "rental-agreement.pdf")
    run_worker_until_idle(db)
    upload_version(client, owner, "service-agreement-mixed.pdf", first["contract_id"])
    run_worker_until_idle(db)
    same = db.get(Document, first["document_id"]).processed_at
    for d in db.get(Contract, first["contract_id"]).documents:
        d.processed_at = same  # both finished "at the same second"
    db.commit()
    assert client.delete(f"{URL}/{first['document_id']}", headers=auth(owner)).status_code == 204
    assert run_worker_until_idle(db) == 0  # the older one went; the newer one is still the source: nothing to redo
