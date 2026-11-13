"""Step 3.4: contracts CRUD — list (filters/sort/pages), details, create, PATCH, delete, actions, ownership."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core import security
from app.core.dates import today
from app.core.security import create_access_token
from app.models import Clause, Contract, ExtractedEntity, RiskAssessment, User
from tests.factories import make_clause, make_contract, make_document, make_reminder, make_risk, make_user

URL = "/api/v1/contracts"


@pytest.fixture(autouse=True)
def fast_bcrypt(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(security, "BCRYPT_ROUNDS", 4)


def auth(user: User) -> dict[str, str]:
    """Skip the login endpoint (tested elsewhere): make a valid access token directly."""
    return {"Authorization": f"Bearer {create_access_token(user.id)[0]}"}


@pytest.fixture
def owner(db: Session) -> User:
    return make_user(db)


@pytest.fixture
def portfolio(db: Session, owner: User) -> dict[str, Contract]:
    """Five contracts with known values, owned by `owner`."""
    t = today()
    c = {
        "lease": make_contract(db, owner, title="Office Lease", contract_type="rental", counterparty="Prestige Estates",
                               expiry_date=t + timedelta(days=12), status="expiring_soon", risk_score=72, risk_level="high",
                               is_favorite=True, contract_value=1080000),
        "msa": make_contract(db, owner, title="Hosting MSA", contract_type="service", counterparty="CloudNine",
                             expiry_date=t + timedelta(days=200), status="active", risk_score=81, risk_level="critical"),
        "nda": make_contract(db, owner, title="Mutual NDA", contract_type="nda", counterparty="Lumen 50%_Retail",
                             expiry_date=t + timedelta(days=600), status="active", risk_score=None, risk_level=None),
        "old": make_contract(db, owner, title="Warehouse Storage", contract_type="rental", counterparty="StoreIt",
                             effective_date=t - timedelta(days=400), expiry_date=t - timedelta(days=5), status="expired", risk_score=33),
        "gone": make_contract(db, owner, title="Archived Deal", contract_type="other", counterparty="X",
                              expiry_date=t + timedelta(days=90), status="archived", risk_score=10),
    }
    make_risk(db, c["lease"])
    make_risk(db, c["lease"])
    make_risk(db, c["lease"], review_status="dismissed")
    return c


def ids(response) -> list[int]:
    return [item["id"] for item in response.json()["items"]]


# ---------- list ----------


def test_list_requires_sign_in(client: TestClient):
    assert client.get(URL).status_code == 401


def test_list_defaults(client: TestClient, owner: User, portfolio: dict):
    body = client.get(URL, headers=auth(owner)).json()
    assert body["total"] == 4  # "all" hides archived
    assert body["page"] == 1 and body["page_size"] == 10 and body["total_pages"] == 1
    assert body["status_counts"] == {"all": 4, "active": 3, "expiring_soon": 1, "expired": 1, "archived": 1}
    lease = next(item for item in body["items"] if item["id"] == portfolio["lease"].id)
    assert lease["open_risks"] == 2  # the dismissed risk doesn't count
    assert lease["contract_value"] == "1080000.00"  # money as an exact decimal string


def test_only_my_contracts_are_listed(client: TestClient, db: Session, owner: User, portfolio: dict):
    someone_else = make_user(db)
    make_contract(db, someone_else, title="Not yours")
    assert client.get(URL, headers=auth(someone_else)).json()["total"] == 1
    assert "Not yours" not in client.get(URL, headers=auth(owner)).text


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("status=active", ["lease", "msa", "nda"]),  # active includes expiring soon
        ("status=expiring_soon", ["lease"]),
        ("status=archived", ["gone"]),
        ("contract_type=rental", ["lease", "old"]),
        ("risk_level=critical", ["msa"]),
        ("favorites_only=true", ["lease"]),
        ("search=cloud", ["msa"]),  # counterparty
        ("search=LEASE", ["lease", "old"]),  # case-insensitive; also matches the type label "Rental / Lease"
        ("search=50%25_", ["nda"]),  # % and _ are matched literally, not as SQL wildcards
        ("search=zzz", []),
    ],
)
def test_filters(client: TestClient, owner: User, portfolio: dict, query: str, expected: list[str]):
    response = client.get(f"{URL}?{query}", headers=auth(owner))
    assert response.status_code == 200
    assert sorted(ids(response)) == sorted(portfolio[k].id for k in expected)


def test_status_counts_ignore_the_status_filter_but_respect_others(client: TestClient, owner: User, portfolio: dict):
    counts = client.get(f"{URL}?status=expired&contract_type=rental", headers=auth(owner)).json()["status_counts"]
    assert counts == {"all": 2, "active": 1, "expiring_soon": 1, "expired": 1, "archived": 0}


def test_sorting_puts_empty_values_last_both_ways(client: TestClient, owner: User, portfolio: dict):
    desc = ids(client.get(f"{URL}?sort_by=risk_score&order=desc", headers=auth(owner)))
    asc = ids(client.get(f"{URL}?sort_by=risk_score&order=asc", headers=auth(owner)))
    p = portfolio
    assert desc == [p["msa"].id, p["lease"].id, p["old"].id, p["nda"].id]
    assert asc == [p["old"].id, p["lease"].id, p["msa"].id, p["nda"].id]
    titles = [i["title"] for i in client.get(f"{URL}?sort_by=title&order=asc", headers=auth(owner)).json()["items"]]
    assert titles == sorted(titles)


def test_pagination(client: TestClient, owner: User, portfolio: dict):
    first = client.get(f"{URL}?page_size=3&sort_by=title&order=asc", headers=auth(owner)).json()
    second = client.get(f"{URL}?page_size=3&page=2&sort_by=title&order=asc", headers=auth(owner)).json()
    assert (first["total"], first["total_pages"], len(first["items"]), len(second["items"])) == (4, 2, 3, 1)
    assert not set(ids_ := [i["id"] for i in first["items"]]) & {i["id"] for i in second["items"]}, ids_
    beyond = client.get(f"{URL}?page_size=3&page=99", headers=auth(owner)).json()
    assert beyond["page"] == 2  # clamped to the last page


@pytest.mark.parametrize("query", ["page=0", "page_size=101", "status=deleted", "sort_by=password_hash", "order=up", "contract_type=lease"])
def test_invalid_query_parameters_are_422(client: TestClient, owner: User, query: str):
    response = client.get(f"{URL}?{query}", headers=auth(owner))
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["location"] == "query"


def test_statuses_follow_the_calendar(client: TestClient, db: Session, owner: User):
    """A contract saved as 'active' whose expiry is now 5 days away is listed as expiring soon."""
    stale = make_contract(db, owner, status="active", expiry_date=today() + timedelta(days=5))
    item = client.get(URL, headers=auth(owner)).json()["items"][0]
    assert item["id"] == stale.id and item["status"] == "expiring_soon"


# ---------- details ----------


def test_details(client: TestClient, db: Session, owner: User):
    contract = make_contract(db, owner, detailed_summary=["One.", "Two."], governing_law="Laws of India")
    doc = make_document(db, contract)
    make_clause(db, contract, doc)
    make_risk(db, contract)
    make_reminder(db, owner, contract)
    make_reminder(db, owner, contract, status="dismissed")
    body = client.get(f"{URL}/{contract.id}", headers=auth(owner)).json()
    assert body["contract"]["id"] == contract.id and body["detailed_summary"] == ["One.", "Two."]
    counts = {k: len(body[k]) for k in ("clauses", "risks", "documents", "reminders")}
    assert counts == {"clauses": 1, "risks": 1, "documents": 1, "reminders": 1}  # the dismissed reminder is left out
    assert "pages" not in body["documents"][0]  # page text has its own endpoint


# ---------- the ownership rule ----------


def test_someone_elses_contract_is_404_like_a_missing_one(client: TestClient, db: Session, portfolio: dict):
    stranger = make_user(db)
    target = portfolio["lease"].id
    theirs = client.get(f"{URL}/{target}", headers=auth(stranger))
    missing = client.get(f"{URL}/999999999", headers=auth(stranger))
    assert theirs.status_code == missing.status_code == 404
    assert theirs.json() == missing.json()  # identical: no hint that the id exists

    for method, path, body in [("patch", f"/{target}", {"title": "Hacked"}), ("delete", f"/{target}", None),
                               ("post", f"/{target}/favorite", None), ("post", f"/{target}/archive", None),
                               ("post", f"/{target}/restore", None)]:
        assert client.request(method.upper(), f"{URL}{path}", json=body, headers=auth(stranger)).status_code == 404, method + path
    bulk = client.post(f"{URL}/bulk", json={"ids": [target], "action": "delete"}, headers=auth(stranger))
    assert bulk.json() == {"action": "delete", "affected": 0}
    assert db.get(Contract, target).title == "Office Lease"


@pytest.mark.parametrize("path", ["/abc", "/0", "/-5"])
def test_invalid_ids_are_422(client: TestClient, owner: User, path: str):
    assert client.get(f"{URL}{path}", headers=auth(owner)).status_code == 422


# ---------- create ----------


def test_create(client: TestClient, owner: User):
    body = {"title": "  Website Maintenance  ", "contract_type": "service", "counterparty": "Pixel Works",
            "effective_date": str(today()), "expiry_date": str(today() + timedelta(days=10)),
            "contract_value": "240000.5", "currency": "usd"}
    response = client.post(URL, json=body, headers=auth(owner))
    assert response.status_code == 201
    created = response.json()
    assert response.headers["location"] == f"/api/v1/contracts/{created['id']}"
    assert created["title"] == "Website Maintenance" and created["currency"] == "USD"
    assert created["status"] == "expiring_soon" and created["contract_value"] == "240000.50"
    assert created["open_risks"] == 0 and created["is_favorite"] is False


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"contract_type": "nda"}, "title"),
        ({"title": "X", "contract_type": "nda"}, "title"),
        ({"title": "Valid", "contract_type": "lease"}, "contract_type"),
        ({"title": "Valid", "contract_type": "nda", "contract_value": "-1"}, "contract_value"),
        ({"title": "Valid", "contract_type": "nda", "contract_value": "1.234"}, "contract_value"),
        ({"title": "Valid", "contract_type": "nda", "currency": "RUPEES"}, "currency"),
        ({"title": "Valid", "contract_type": "nda", "effective_date": "2027-01-01", "expiry_date": "2026-01-01"}, "expiry_date"),
        ({"title": "Valid", "contract_type": "nda", "status": "active"}, "status"),
        ({"title": "Valid", "contract_type": "nda", "user_id": 1}, "user_id"),
    ],
)
def test_create_validation(client: TestClient, owner: User, body: dict, field: str):
    response = client.post(URL, json=body, headers=auth(owner))
    assert response.status_code == 422
    assert field in {d["field"] for d in response.json()["error"]["details"]}


# ---------- PATCH ----------


def test_patch_changes_only_what_is_sent(client: TestClient, owner: User, portfolio: dict):
    lease = portfolio["lease"]
    response = client.patch(f"{URL}/{lease.id}", json={"counterparty": "Prestige Group"}, headers=auth(owner))
    assert response.status_code == 200
    body = response.json()
    assert body["counterparty"] == "Prestige Group"
    assert body["title"] == "Office Lease" and body["contract_value"] == "1080000.00"  # untouched


def test_patch_recomputes_status_and_verifies_key_terms(client: TestClient, db: Session, owner: User, portfolio: dict):
    msa = portfolio["msa"]
    entity = ExtractedEntity(contract_id=msa.id, entity_type="expiry_date", label="Expiry date", raw_value="x", page_number=1)
    db.add(entity)
    db.flush()
    new_expiry = today() + timedelta(days=7)
    body = client.patch(f"{URL}/{msa.id}", json={"expiry_date": str(new_expiry)}, headers=auth(owner)).json()
    assert body["status"] == "expiring_soon"
    db.refresh(entity)
    assert entity.user_verified is True and entity.normalized_value == str(new_expiry)


def test_patch_null_clears_optional_fields_but_not_required_ones(client: TestClient, owner: User, portfolio: dict):
    lease = portfolio["lease"]
    cleared = client.patch(f"{URL}/{lease.id}", json={"expiry_date": None}, headers=auth(owner)).json()
    assert cleared["expiry_date"] is None and cleared["status"] == "active"  # no end date → active
    for field in ("title", "contract_type"):
        response = client.patch(f"{URL}/{lease.id}", json={field: None}, headers=auth(owner))
        assert response.status_code == 422 and response.json()["error"]["details"][0]["field"] == field


def test_patch_expiry_before_the_stored_effective_date_is_422_not_500(client: TestClient, db: Session, owner: User, portfolio: dict):
    """Regression: only expiry_date is sent, so the schema can't compare; the service must (it was a 500)."""
    old = portfolio["old"]
    before = old.effective_date - timedelta(days=1)
    response = client.patch(f"{URL}/{old.id}", json={"expiry_date": str(before)}, headers=auth(owner))
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "expiry_date"
    db.expire_all()
    assert db.get(Contract, old.id).expiry_date != before  # nothing saved


def test_patch_cant_change_status_or_owner(client: TestClient, owner: User, portfolio: dict):
    for body in ({"status": "archived"}, {"user_id": 1}, {"open_risks": 0}):
        assert client.patch(f"{URL}/{portfolio['msa'].id}", json=body, headers=auth(owner)).status_code == 422


def test_archived_contracts_stay_archived_when_edited(client: TestClient, owner: User, portfolio: dict):
    body = client.patch(f"{URL}/{portfolio['gone'].id}", json={"expiry_date": str(today() + timedelta(days=3))}, headers=auth(owner)).json()
    assert body["status"] == "archived"


# ---------- delete & actions ----------


def test_delete_removes_the_contract_and_its_contents(client: TestClient, db: Session, owner: User, portfolio: dict):
    lease = portfolio["lease"]
    make_clause(db, lease)
    response = client.delete(f"{URL}/{lease.id}", headers=auth(owner))
    assert response.status_code == 204 and response.content == b""
    assert client.get(f"{URL}/{lease.id}", headers=auth(owner)).status_code == 404
    assert db.scalar(select(func.count()).select_from(RiskAssessment).where(RiskAssessment.contract_id == lease.id)) == 0
    assert db.scalar(select(func.count()).select_from(Clause).where(Clause.contract_id == lease.id)) == 0
    assert client.delete(f"{URL}/{lease.id}", headers=auth(owner)).status_code == 404  # already gone


def test_favorite_toggles(client: TestClient, owner: User, portfolio: dict):
    nda = portfolio["nda"].id
    assert client.post(f"{URL}/{nda}/favorite", headers=auth(owner)).json() == {"id": nda, "is_favorite": True}
    assert client.post(f"{URL}/{nda}/favorite", headers=auth(owner)).json() == {"id": nda, "is_favorite": False}


def test_archive_and_restore(client: TestClient, db: Session, owner: User, portfolio: dict):
    lease = portfolio["lease"].id
    assert client.post(f"{URL}/{lease}/archive", headers=auth(owner)).json()["status"] == "archived"
    assert lease not in ids(client.get(URL, headers=auth(owner)))
    # While archived, its expiry passes → restore recomputes "expired", not the old "expiring soon".
    db.execute(update(Contract).where(Contract.id == lease).values(expiry_date=today() - timedelta(days=1)))
    assert client.post(f"{URL}/{lease}/restore", headers=auth(owner)).json()["status"] == "expired"


def test_bulk_actions(client: TestClient, owner: User, portfolio: dict):
    p = portfolio
    targets = [p["msa"].id, p["nda"].id, p["msa"].id]  # duplicates are counted once
    assert client.post(f"{URL}/bulk", json={"ids": targets, "action": "archive"}, headers=auth(owner)).json()["affected"] == 2
    assert client.post(f"{URL}/bulk", json={"ids": targets, "action": "restore"}, headers=auth(owner)).json()["affected"] == 2
    assert client.post(f"{URL}/bulk", json={"ids": targets, "action": "delete"}, headers=auth(owner)).json()["affected"] == 2
    assert client.post(f"{URL}/bulk", json={"ids": [], "action": "delete"}, headers=auth(owner)).status_code == 422
    assert client.post(f"{URL}/bulk", json={"ids": [1], "action": "explode"}, headers=auth(owner)).status_code == 422
