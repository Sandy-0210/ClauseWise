"""Step 6.6 — clauses, compare, semantic search and reports through the API."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import storage
from app.models import Contract, User
from app.rag.llm import FakeLLM, LLMError
from app.services import analysis as analysis_service
from tests.api.test_processing import run_worker_until_idle, upload_sample
from tests.factories import auth, make_user

API = "/api/v1"


@pytest.fixture(autouse=True)
def upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "uploads"
    folder.mkdir()
    monkeypatch.setattr(storage, "upload_root", lambda: folder)
    return folder


@pytest.fixture
def owner(client: TestClient, db: Session) -> User:
    user = make_user(db)
    upload_sample(client, user, "rental-agreement.pdf")
    upload_sample(client, user, "service-agreement-mixed.pdf")
    run_worker_until_idle(db)
    return user


def contract_id(db: Session, user: User, title: str) -> int:
    return db.query(Contract.id).filter(Contract.user_id == user.id, Contract.title == title).scalar()


# ---------- clauses ----------


def test_clauses_list_filter_and_ownership(client: TestClient, db: Session, owner: User):
    lease = contract_id(db, owner, "Rental agreement")
    clauses = client.get(f"{API}/contracts/{lease}/clauses", headers=auth(owner)).json()
    assert len(clauses) == 12 and clauses[0]["title"] == "Term" and clauses[0]["page_number"] == 1
    payments = client.get(f"{API}/contracts/{lease}/clauses", params={"clause_type": "payment"}, headers=auth(owner)).json()
    assert {c["title"] for c in payments} == {"Rent", "Rent Increase"}
    stranger = make_user(db)
    assert client.get(f"{API}/contracts/{lease}/clauses", headers=auth(stranger)).json()["error"]["code"] == "CONTRACT_NOT_FOUND"
    assert client.get(f"{API}/clauses/{clauses[0]['id']}", headers=auth(stranger)).json()["error"]["code"] == "CLAUSE_NOT_FOUND"


def test_correct_a_clause(client: TestClient, db: Session, owner: User):
    lease = contract_id(db, owner, "Rental agreement")
    clauses = client.get(f"{API}/contracts/{lease}/clauses", headers=auth(owner)).json()
    painting = next(c for c in clauses if c["title"] == "Painting On Exit")
    changed = client.patch(f"{API}/clauses/{painting['id']}", headers=auth(owner),
                           json={"clause_type": "payment", "plain_english": "I pay Rs. 15,000 when I move out."}).json()
    assert (changed["clause_type"], changed["plain_english_source"]) == ("payment", "user")
    assert client.patch(f"{API}/clauses/{painting['id']}", headers=auth(owner), json={"clause_type": "banana"}).status_code == 422
    assert client.get(f"{API}/clauses/{painting['id']}", headers=auth(owner)).json()["plain_english"] == "I pay Rs. 15,000 when I move out."


def test_explain_again(client: TestClient, db: Session, owner: User, monkeypatch: pytest.MonkeyPatch):
    lease = contract_id(db, owner, "Rental agreement")
    clauses = client.get(f"{API}/contracts/{lease}/clauses", headers=auth(owner)).json()
    painting = next(c for c in clauses if c["title"] == "Painting On Exit")
    url = f"{API}/clauses/{painting['id']}/explain"

    monkeypatch.setattr(analysis_service, "get_llm", lambda: FakeLLM(['{"plain_english": "You pay Rs. 15,000 to repaint on exit."}']))
    good = client.post(url, headers=auth(owner)).json()
    assert (good["plain_english"], good["plain_english_source"]) == ("You pay Rs. 15,000 to repaint on exit.", "ai")

    monkeypatch.setattr(analysis_service, "get_llm", lambda: FakeLLM(['{"plain_english": "You pay Rs. 50,000."}']))
    wrong = client.post(url, headers=auth(owner))
    assert wrong.status_code == 422 and wrong.json()["error"]["code"] == "EXPLANATION_FAILED"
    assert client.get(f"{API}/clauses/{painting['id']}", headers=auth(owner)).json()["plain_english"].startswith("You pay Rs. 15,000")

    monkeypatch.setattr(analysis_service, "get_llm", lambda: FakeLLM(error=LLMError("LLM_UNAVAILABLE", "Start Ollama")))
    down = client.post(url, headers=auth(owner))
    assert down.status_code == 503 and down.json()["error"]["code"] == "LLM_UNAVAILABLE"


# ---------- compare ----------


def test_compare_two_contracts(client: TestClient, db: Session, owner: User):
    lease, service = contract_id(db, owner, "Rental agreement"), contract_id(db, owner, "Service agreement mixed")
    response = client.post(f"{API}/contracts/compare", headers=auth(owner), json={"contract_a_id": lease, "contract_b_id": service})
    assert response.status_code == 200
    body = response.json()
    rows = {r["aspect"]: r for r in body["rows"]}
    assert (rows["Renews automatically"]["a"], rows["Renews automatically"]["b"]) == ("No", "Yes")
    assert (rows["Ends"]["a"], rows["Ends"]["b"]) == ("31 Jan 2027", "31 Oct 2027")
    assert rows["Governing law"]["same"] is True and rows["Notice period"]["a"] == "60 days"
    assert rows["Clause: security deposit"]["b"] == "—" and "Liability capped at 3 months of fees" in rows["Risks found"]["b"]
    assert "Renews automatically" in body["differences"] and "Governing law" not in body["differences"]


def test_compare_rules(client: TestClient, db: Session, owner: User):
    lease = contract_id(db, owner, "Rental agreement")
    same = client.post(f"{API}/contracts/compare", headers=auth(owner), json={"contract_a_id": lease, "contract_b_id": lease})
    assert same.status_code == 422 and same.json()["error"]["code"] == "SAME_CONTRACT"
    stranger = make_user(db)
    other = client.post(f"{API}/contracts/compare", headers=auth(stranger), json={"contract_a_id": lease, "contract_b_id": lease + 1})
    assert other.status_code == 404


# ---------- semantic search ----------


def test_semantic_search_finds_the_right_contract(client: TestClient, db: Session, owner: User):
    body = client.get(f"{API}/contracts/search/semantic", params={"q": "contracts that renew automatically"}, headers=auth(owner)).json()
    assert body["results"] and body["results"][0]["contract_title"] == "Service agreement mixed"
    top = body["results"][0]
    assert top["page_number"] == 1 and "renews automatically" in top["snippet"] and 0 < top["score"] <= 1 and top["matches"] >= 1
    assert len({r["contract_id"] for r in body["results"]}) == len(body["results"])  # one row per contract


def test_semantic_search_ignores_weak_matches_without_the_query_words(client: TestClient, db: Session):
    """The live 6.6 case: with a job offer indexed, the cricket question scored 0.21 (threshold 0.20) and was returned."""
    user = make_user(db)
    upload_sample(client, user, "employment-offer.pdf")
    run_worker_until_idle(db)
    params = {"q": "who won the cricket match"}
    assert client.get(f"{API}/contracts/search/semantic", params=params, headers=auth(user)).json()["results"] == []
    found = client.get(f"{API}/contracts/search/semantic", params={"q": "work for a competitor after leaving"}, headers=auth(user)).json()
    assert [r["contract_title"] for r in found["results"]] == ["Employment offer"]


def test_semantic_search_stays_inside_my_contracts(client: TestClient, db: Session, owner: User):
    stranger = make_user(db)
    assert client.get(f"{API}/contracts/search/semantic", params={"q": "security deposit"}, headers=auth(stranger)).json()["results"] == []
    nothing = client.get(f"{API}/contracts/search/semantic", params={"q": "who won the cricket match"}, headers=auth(owner)).json()
    assert nothing["results"] == []
    assert client.get(f"{API}/contracts/search/semantic", params={"q": "x"}, headers=auth(owner)).status_code == 422


# ---------- reports ----------


def test_contract_report_is_a_snapshot(client: TestClient, db: Session, owner: User):
    lease = contract_id(db, owner, "Rental agreement")
    made = client.post(f"{API}/reports", headers=auth(owner), json={"kind": "contract", "contract_id": lease})
    assert made.status_code == 201
    report = made.json()
    content = report["content"]
    assert report["title"] == "Rental agreement — Contract report" and content["kind"] == "contract"
    assert set(content) >= {"contract", "executiveSummary", "keyTerms", "clauses", "risks", "payments", "dates"}  # the frontend layout
    assert content["contract"]["riskScore"] == 62 and len(content["clauses"]) == 12 and len(content["risks"]) == 4
    assert {"label": "Expiry date", "date": "2027-01-31"} in content["dates"] and content["notLegalAdvice"] is True
    client.patch(f"{API}/contracts/{lease}", headers=auth(owner), json={"title": "Renamed lease"})
    again = client.get(f"{API}/reports/{report['id']}", headers=auth(owner)).json()
    assert again["content"]["contract"]["title"] == "Rental agreement"  # a snapshot: later changes don't rewrite it


def test_portfolio_report_list_and_delete(client: TestClient, db: Session, owner: User):
    made = client.post(f"{API}/reports", headers=auth(owner), json={"kind": "portfolio"}).json()
    totals = made["content"]["totals"]
    assert made["contract_id"] is None and totals["contracts"] == 2 and totals["openRisks"] == 7
    assert {r["level"] for r in made["content"]["riskDistribution"]} >= {"high", "medium"}
    listed = client.get(f"{API}/reports", headers=auth(owner)).json()
    assert [r["id"] for r in listed] == [made["id"]] and "content" not in listed[0]
    stranger = make_user(db)
    assert client.get(f"{API}/reports/{made['id']}", headers=auth(stranger)).json()["error"]["code"] == "REPORT_NOT_FOUND"
    assert client.delete(f"{API}/reports/{made['id']}", headers=auth(owner)).status_code == 204
    assert client.get(f"{API}/reports/{made['id']}", headers=auth(owner)).status_code == 404


@pytest.mark.parametrize("body", [{"kind": "contract"}, {"kind": "portfolio", "contract_id": 1}, {"kind": "weekly"}])
def test_report_validation(client: TestClient, owner: User, body: dict):
    assert client.post(f"{API}/reports", headers=auth(owner), json=body).status_code == 422


# ---------- step 7.7: what the Reports page needs ----------


def test_contract_report_with_chosen_sections_and_key_dates(client: TestClient, db: Session, owner: User):
    lease = contract_id(db, owner, "Rental agreement")
    body = {"kind": "contract", "contract_id": lease, "sections": ["risks", "summary"]}
    content = client.post(f"{API}/reports", headers=auth(owner), json=body).json()["content"]
    assert content["sections"] == ["summary", "risks"]  # in the printed order, whatever order they were sent in
    labels = [d["label"] for d in content["dates"]]
    assert "Last day to give notice" in labels and {"label": "Expiry date", "date": "2027-01-31"} in content["dates"]
    assert [d["date"] for d in content["dates"]] == sorted(d["date"] for d in content["dates"])
    bad = client.post(f"{API}/reports", headers=auth(owner), json={**body, "sections": ["appendix"]})
    assert bad.status_code == 422 and bad.json()["error"]["details"][0]["field"].startswith("sections")


def test_report_list_shows_the_risk_level_and_portfolio_lists_what_expires(client: TestClient, db: Session, owner: User,
                                                                           monkeypatch: pytest.MonkeyPatch):
    from datetime import date

    from app.services import reports as reports_service

    monkeypatch.setattr(reports_service, "today", lambda: date(2026, 12, 1))
    lease = contract_id(db, owner, "Rental agreement")
    client.post(f"{API}/reports", headers=auth(owner), json={"kind": "contract", "contract_id": lease})
    portfolio = client.post(f"{API}/reports", headers=auth(owner), json={"kind": "portfolio"}).json()["content"]
    # the lease ends 31 Jan 2027 (within 90 days of 1 Dec 2026); the service agreement ends 31 Oct 2027 (not)
    assert portfolio["expiring"] == [{"title": "Rental agreement", "expiryDate": "2027-01-31", "autoRenewal": False}]
    rows = client.get(f"{API}/reports", headers=auth(owner)).json()
    assert {r["kind"]: r["risk_level"] for r in rows} == {"portfolio": None, "contract": "high"}
