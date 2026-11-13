"""Step 3.5: portfolio risks, key terms and the dashboard."""

from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.dates import today
from app.models import ActivityLog, ExtractedEntity, User
from tests.factories import auth, make_clause, make_contract, make_document, make_reminder, make_risk, make_user


@pytest.fixture
def owner(db: Session) -> User:
    return make_user(db)


@pytest.fixture
def analysed(db: Session, owner: User):
    """Two analysed contracts with risks, plus an archived and a processing one that must be ignored."""
    lease = make_contract(db, owner, title="Office Lease", risk_score=72, risk_level="high")
    make_document(db, lease)
    clause = make_clause(db, lease)
    make_risk(db, lease, clause, severity="high", category="termination", title="Auto renewal")
    make_risk(db, lease, severity="low", category="financial", review_status="dismissed")
    msa = make_contract(db, owner, title="Hosting MSA", risk_score=81, risk_level="critical")
    make_risk(db, msa, severity="critical", category="liability", title="Uncapped liability")
    for status in ("archived", "processing"):
        hidden = make_contract(db, owner, status=status, risk_score=50, risk_level="medium")
        make_risk(db, hidden, severity="medium")
    return {"lease": lease, "msa": msa, "clause": clause}


# ---------- risks ----------


def test_risks_list_most_severe_first_with_context(client: TestClient, owner: User, analysed: dict):
    body = client.get("/api/v1/risks", headers=auth(owner)).json()
    assert body["total"] == 3  # archived and processing contracts are left out
    first, second = body["items"][:2]
    assert (first["severity"], first["contract_title"]) == ("critical", "Hosting MSA")
    assert (second["clause_title"], second["document_id"] is not None) == ("Termination", True)


@pytest.mark.parametrize(("query", "total"), [("severity=high", 1), ("review_status=dismissed", 1), ("category=liability", 1),
                                              ("search=renewal", 1), ("search=hosting", 1), ("severity=medium", 0)])
def test_risk_filters(client: TestClient, owner: User, analysed: dict, query: str, total: int):
    assert client.get(f"/api/v1/risks?{query}", headers=auth(owner)).json()["total"] == total


def test_risk_summary(client: TestClient, owner: User, analysed: dict):
    body = client.get("/api/v1/risks/summary", headers=auth(owner)).json()
    assert body["open_by_severity"] == {"critical": 1, "high": 1, "medium": 0, "low": 0}  # dismissed isn't open
    assert body["by_review_status"] == {"open": 2, "reviewed": 0, "accepted": 0, "dismissed": 1}
    categories = {"financial", "legal", "operational", "compliance", "termination", "liability", "privacy", "other"}
    assert set(body["open_by_category"]) == categories  # every key present, even with 0
    assert [c["title"] for c in body["riskiest_contracts"]] == ["Hosting MSA", "Office Lease"]


def test_review_status_change_updates_the_open_count(client: TestClient, owner: User, analysed: dict):
    risk_id = client.get("/api/v1/risks?severity=high", headers=auth(owner)).json()["items"][0]["id"]
    body = client.patch(f"/api/v1/risks/{risk_id}", json={"review_status": "accepted"}, headers=auth(owner)).json()
    assert body["risk"]["review_status"] == "accepted" and body["contract_open_risks"] == 0
    assert client.get(f"/api/v1/contracts/{analysed['lease'].id}", headers=auth(owner)).json()["contract"]["open_risks"] == 0


def test_risks_are_private(client: TestClient, db: Session, owner: User, analysed: dict):
    stranger = make_user(db)
    assert client.get("/api/v1/risks", headers=auth(stranger)).json()["total"] == 0
    risk_id = client.get("/api/v1/risks", headers=auth(owner)).json()["items"][0]["id"]
    assert client.patch(f"/api/v1/risks/{risk_id}", json={"review_status": "dismissed"}, headers=auth(stranger)).status_code == 404
    assert client.patch(f"/api/v1/risks/{risk_id}", json={"review_status": "deleted"}, headers=auth(owner)).status_code == 422


# ---------- key terms ----------


def test_verify_and_correct_a_key_term(client: TestClient, db: Session, owner: User, analysed: dict):
    entity = ExtractedEntity(contract_id=analysed["lease"].id, entity_type="notice_period", label="Notice period",
                             raw_value="two months", normalized_value="60", page_number=4)
    db.add(entity)
    db.flush()
    assert client.post(f"/api/v1/entities/{entity.id}/verify", headers=auth(owner)).json()["user_verified"] is True
    corrected = client.patch(f"/api/v1/entities/{entity.id}", json={"raw_value": "ninety (90) days", "normalized_value": "90"},
                             headers=auth(owner)).json()
    assert (corrected["raw_value"], corrected["normalized_value"], corrected["user_verified"]) == ("ninety (90) days", "90", True)
    assert client.post(f"/api/v1/entities/{entity.id}/verify", headers=auth(make_user(db))).status_code == 404


# ---------- dashboard ----------


def test_dashboard(client: TestClient, db: Session, owner: User):
    t = today()
    soon = make_contract(db, owner, title="Expiring Lease", expiry_date=t + timedelta(days=12), status="expiring_soon",
                         risk_score=72, risk_level="high", contract_value=Decimal("1080000"))
    make_risk(db, soon)
    make_contract(db, owner, title="Old", expiry_date=t - timedelta(days=3), status="expired", risk_level="critical",
                  risk_score=90, contract_value=Decimal("5"), effective_date=t - timedelta(days=400))
    make_contract(db, owner, title="Archived", status="archived", contract_value=Decimal("7"))
    make_reminder(db, owner, soon, due_date=t - timedelta(days=1))
    make_reminder(db, owner, due_date=t + timedelta(days=45))  # beyond 30 days
    db.add(ActivityLog(user_id=owner.id, action="analyzed", message="Analysis complete: Expiring Lease"))
    db.flush()

    body = client.get("/api/v1/dashboard", headers=auth(owner)).json()
    assert body["stats"] == {"total_contracts": 2, "active_contracts": 1, "expiring_in_30_days": 1, "high_risk_contracts": 1,
                             "open_risks": 1, "portfolio_value": "1080000.00"}  # expired/archived values not counted
    assert [x["count"] for x in body["risk_distribution"]] == [0, 1, 0, 0]  # critical, high, medium, low (in force only)
    assert len(body["expiry_timeline"]) == 12 and body["expiry_timeline"][0]["month"] == f"{t:%Y-%m}"
    assert sum(m["count"] for m in body["expiry_timeline"]) == 1
    assert [r["contract_title"] for r in body["upcoming_deadlines"]] == ["Expiring Lease"]
    assert [c["title"] for c in body["needs_attention"]] == ["Expiring Lease"]
    assert body["recent_activity"][0]["message"] == "Analysis complete: Expiring Lease"


def test_dashboard_is_private(client: TestClient, db: Session, owner: User):
    make_contract(db, owner)
    assert client.get("/api/v1/dashboard", headers=auth(make_user(db))).json()["stats"]["total_contracts"] == 0
