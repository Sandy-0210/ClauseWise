"""
Step 8.5 — security tests.

1. Cross-user sweep (T-SEC-01 on EVERY endpoint): a second user uses the demo account's real ids on every endpoint
   that takes an id, in the path, the body or the query. Each answer must look exactly like the answer for an id that
   doesn't exist (no hint that it exists), and not one of the demo account's rows may change.
   The list of endpoints comes from the API's own OpenAPI description, so a new endpoint fails the test until it is
   added here.
2. Tokens, SQL injection, stored script text, upload abuse and the lockout — see the sections below.
"""

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core import storage
from app.models import (
    Base,
    ChatMessage,
    ChatSession,
    Clause,
    Contract,
    Document,
    ExtractedEntity,
    RefreshToken,
    Reminder,
    Report,
    RiskAssessment,
    User,
)
from tests.factories import auth, make_contract, make_document, make_reminder, make_risk, make_user, owned_rows

API = "/api/v1"
MISSING = 999_999_999


@pytest.fixture(autouse=True)
def upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "uploads"
    folder.mkdir()
    monkeypatch.setattr(storage, "upload_root", lambda: folder)
    return folder


@pytest.fixture
def demo(db: Session) -> User:
    """The full demo workspace (contracts, documents, analysis, chats, reports) as the victim."""
    from scripts.seed import DATA_FILE, seed

    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    user = db.scalar(select(User).where(User.email == data["user"]["email"]))
    if user is None:  # the test database normally holds the seed; make it if not
        seed(db, data, "a-test-only-password")
        user = db.scalar(select(User).where(User.email == data["user"]["email"]))
    db.add(RefreshToken(user_id=user.id, token_hash="d" * 64, device_label="Demo laptop", expires_at=datetime.now(UTC) + timedelta(days=1)))
    db.flush()
    return user


def first_id(db: Session, statement) -> int:
    value = db.scalar(statement.limit(1))
    assert value is not None, f"the demo workspace has no row for: {statement}"
    return value


def demo_ids(db: Session, demo: User) -> dict[str, int]:
    contracts = select(Contract.id).where(Contract.user_id == demo.id)
    documents = select(Document.id).where(Document.contract_id.in_(contracts))
    sessions = select(ChatSession.id).where(ChatSession.user_id == demo.id)
    return {
        "contract_id": first_id(db, contracts),
        "document_id": first_id(db, documents),
        "page_number": 1,
        "clause_id": first_id(db, select(Clause.id).where(Clause.contract_id.in_(contracts))),
        "entity_id": first_id(db, select(ExtractedEntity.id).where(ExtractedEntity.contract_id.in_(contracts))),
        "risk_id": first_id(db, select(RiskAssessment.id).where(RiskAssessment.contract_id.in_(contracts))),
        "reminder_id": first_id(db, select(Reminder.id).where(Reminder.user_id == demo.id)),
        "session_id": first_id(db, sessions),
        "message_id": first_id(db, select(ChatMessage.id).where(ChatMessage.session_id.in_(sessions), ChatMessage.role == "assistant")),
        "report_id": first_id(db, select(Report.id).where(Report.user_id == demo.id)),
        "refresh_session_id": first_id(db, select(RefreshToken.id).where(RefreshToken.user_id == demo.id)),
    }


def snapshot(db: Session, user_id: int) -> dict[str, list[tuple]]:
    """Every column of every row the user owns (through the CASCADE foreign keys), to prove nothing was changed."""
    db.expire_all()
    rows: dict[str, list[tuple]] = {}
    for table, keys in owned_rows(db, user_id).items():
        pk = [c.name for c in Base.metadata.tables[table].primary_key.columns]
        everything = db.execute(text(f"SELECT * FROM {table}")).mappings().all()
        rows[table] = sorted(tuple(r.values()) for r in everything if tuple(r[c] for c in pk) in keys)
    return rows


# Every endpoint with an id in its path, with a body that passes validation (so the ownership check is what answers,
# not a 422). The session id of /users/me/sessions/{session_id} is a refresh token (a signed-in device).
PATH_ENDPOINTS: dict[tuple[str, str], dict | None] = {
    ("get", "/contracts/{contract_id}"): None,
    ("patch", "/contracts/{contract_id}"): {"title": "Hacked"},
    ("delete", "/contracts/{contract_id}"): None,
    ("post", "/contracts/{contract_id}/favorite"): None,
    ("post", "/contracts/{contract_id}/archive"): None,
    ("post", "/contracts/{contract_id}/restore"): None,
    ("get", "/contracts/{contract_id}/clauses"): None,
    ("get", "/clauses/{clause_id}"): None,
    ("patch", "/clauses/{clause_id}"): {"plain_english": "Hacked"},
    ("post", "/clauses/{clause_id}/explain"): None,
    ("get", "/documents/{document_id}"): None,
    ("delete", "/documents/{document_id}"): None,
    ("get", "/documents/{document_id}/status"): None,
    ("get", "/documents/{document_id}/file"): None,
    ("get", "/documents/{document_id}/pages/{page_number}"): None,
    ("get", "/documents/{document_id}/chunks"): None,
    ("post", "/documents/{document_id}/reprocess"): None,
    ("patch", "/reminders/{reminder_id}"): {"title": "Hacked"},
    ("delete", "/reminders/{reminder_id}"): None,
    ("post", "/reminders/{reminder_id}/complete"): None,
    ("post", "/reminders/{reminder_id}/reopen"): None,
    ("post", "/reminders/{reminder_id}/snooze"): {"days": 7},
    ("post", "/reminders/{reminder_id}/restore"): None,
    ("patch", "/risks/{risk_id}"): {"review_status": "dismissed"},
    ("post", "/entities/{entity_id}/verify"): None,
    ("patch", "/entities/{entity_id}"): {"raw_value": "Hacked"},
    ("get", "/chat/sessions/{session_id}"): None,
    ("patch", "/chat/sessions/{session_id}"): {"title": "Hacked"},
    ("delete", "/chat/sessions/{session_id}"): None,
    ("post", "/chat/sessions/{session_id}/messages"): {"content": "What is the rent?"},
    ("post", "/chat/sessions/{session_id}/messages/stream"): {"content": "What is the rent?"},
    ("post", "/chat/sessions/{session_id}/messages/{message_id}/feedback"): {"feedback": "down"},
    ("get", "/reports/{report_id}"): None,
    ("delete", "/reports/{report_id}"): None,
    ("delete", "/users/me/sessions/{session_id}"): None,
}


def fill(path: str, ids: dict[str, int]) -> str:
    if path.startswith("/users/me/sessions/"):
        ids = {**ids, "session_id": ids["refresh_session_id"]}
    return re.sub(r"\{(\w+)\}", lambda m: str(ids[m.group(1)]), path)


def error_of(response) -> tuple[int, str, str]:
    error = response.json()["error"]
    return response.status_code, error["code"], error["message"]


def test_the_sweep_covers_every_endpoint_that_takes_an_id(client: TestClient):
    spec = client.get(f"{API}/openapi.json").json()
    with_ids = {(method, path.removeprefix(API)) for path, ops in spec["paths"].items() for method in ops if "{" in path}
    assert with_ids == set(PATH_ENDPOINTS), "add the new endpoint to PATH_ENDPOINTS"


def test_another_users_ids_in_the_path_look_like_missing_ones_and_change_nothing(client: TestClient, db: Session, demo: User):
    ids = demo_ids(db, demo)
    before = snapshot(db, demo.id)
    stranger = make_user(db)
    headers = auth(stranger)
    missing = dict.fromkeys(ids, MISSING) | {"page_number": 1}
    for (method, path), body in PATH_ENDPOINTS.items():
        theirs = client.request(method.upper(), API + fill(path, ids), json=body, headers=headers)
        absent = client.request(method.upper(), API + fill(path, missing), json=body, headers=headers)
        assert theirs.status_code == 404, (method, path, theirs.status_code, theirs.text[:200])
        assert error_of(theirs) == error_of(absent), (method, path)  # identical: no hint that the id exists
    assert snapshot(db, demo.id) == before


def test_another_users_ids_in_a_body_or_query_are_refused(client: TestClient, db: Session, demo: User):
    ids = demo_ids(db, demo)
    before = snapshot(db, demo.id)
    stranger = make_user(db)
    headers = auth(stranger)
    own_contract = make_contract(db, stranger)
    own_reminder = make_reminder(db, stranger)
    own_chat = ChatSession(user_id=stranger.id, title="Mine")
    db.add(own_chat)
    db.flush()
    theirs = ids["contract_id"]

    def call(method: str, path: str, **kwargs):
        return client.request(method, API + path, headers=headers, **kwargs)

    # Each request is made twice: with the demo's id and with an id that doesn't exist. The answers must be the same
    # answer (404; 422 "choose one of your contracts" where the id is a field; an empty list for a list filter).
    cases = {
        "compare": lambda c: call("POST", "/contracts/compare", json={"contract_a_id": own_contract.id, "contract_b_id": c}),
        "new reminder": lambda c: call("POST", "/reminders", json={"title": "x", "due_date": "2027-01-01", "contract_id": c}),
        "move my reminder": lambda c: call("PATCH", f"/reminders/{own_reminder.id}", json={"contract_id": c}),
        "new chat": lambda c: call("POST", "/chat/sessions", json={"scope": "selected", "contract_ids": [c]}),
        "rescope my chat": lambda c: call("PATCH", f"/chat/sessions/{own_chat.id}", json={"scope": "selected", "contract_ids": [c]}),
        "report": lambda c: call("POST", "/reports", json={"kind": "contract", "contract_id": c}),
        "documents of": lambda c: call("GET", "/documents", params={"contract_id": c}),
        "reminders of": lambda c: call("GET", "/reminders", params={"contract_id": c}),
        "risks of": lambda c: call("GET", "/risks", params={"contract_id": c}),
        "new version of": lambda c: call("POST", "/documents/upload", data={"contract_id": str(c)},
                                         files={"file": ("x.pdf", storage.pdf_bytes_for_tests(1), "application/pdf")}),
        "feedback on their message in my chat": lambda m: call("POST", f"/chat/sessions/{own_chat.id}/messages/{m}/feedback",
                                                               json={"feedback": "up"}),
    }
    for name, request in cases.items():
        target = ids["message_id"] if name.startswith("feedback") else theirs
        response, absent = request(target), request(MISSING)
        assert response.status_code in (200, 404, 422), (name, response.status_code, response.text[:200])
        assert (response.status_code, response.json()) == (absent.status_code, absent.json()), name

    bulk = call("POST", "/contracts/bulk", json={"ids": [theirs], "action": "delete"})
    assert bulk.status_code == 200 and bulk.json()["affected"] == 0
    assert snapshot(db, demo.id) == before


def test_lists_and_exports_show_nothing_of_another_user(client: TestClient, db: Session, demo: User):
    stranger = make_user(db)
    titles = db.scalars(select(Contract.title).where(Contract.user_id == demo.id)).all()
    secrets = [demo.email, demo.full_name, *titles]
    for path in ["/auth/me", "/contracts", "/documents", "/reminders", "/reminders/badge", "/risks", "/risks/summary", "/dashboard",
                 "/chat/sessions", "/reports", "/users/me/settings", "/users/me/sessions", "/users/me/export",
                 "/contracts/search/semantic?q=rent"]:
        response = client.get(API + path, headers=auth(stranger))
        assert response.status_code == 200, (path, response.status_code)
        leaked = [s for s in secrets if s in response.text]
        assert leaked == [], (path, leaked)


# ---------- tokens (more cases than tests/api/test_auth.py) ----------


def _signed(**claims) -> str:
    """A token signed with the REAL secret, but with something wrong inside."""
    import jwt

    from app.core.config import get_settings

    now = int(datetime.now(UTC).timestamp())
    base = {"sub": "1", "type": "access", "iat": now, "exp": now + 900}
    payload = {k: v for k, v in {**base, **claims}.items() if v is not None}
    return jwt.encode(payload, get_settings().jwt_secret_key.get_secret_value(), algorithm="HS256")


@pytest.mark.parametrize(("label", "claims"), [
    ("no expiry", {"exp": None}),
    ("no subject", {"sub": None}),
    ("subject is not a number", {"sub": "1 OR 1=1"}),
    ("subject is a negative number", {"sub": "-1"}),
    ("session id is text", {"sid": "abc"}),
    ("a refresh-type token", {"type": "refresh"}),
])
def test_well_signed_but_wrong_tokens_are_refused(client: TestClient, db: Session, label: str, claims: dict):
    user = make_user(db)
    response = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {_signed(**{'sub': str(user.id), **claims})}"})
    assert response.status_code == 401 and response.json()["error"]["code"] == "INVALID_TOKEN", label


def test_access_tokens_live_15_minutes_at_most(client: TestClient, db: Session):
    """An access token can't be withdrawn early (it is checked by its signature alone), so it must be short-lived.
    Signing out, changing the password or removing a device ends the REFRESH token at once."""
    import jwt

    from app.core.security import create_access_token

    token, expires_in = create_access_token(make_user(db).id)
    claims = jwt.decode(token, options={"verify_signature": False})
    assert expires_in == 900 and claims["exp"] - claims["iat"] == 900


def test_other_websites_get_no_cors_permission(client: TestClient):
    """A page on another site can't read API answers with the user's cookie: the browser needs this header to allow it."""
    preflight = client.options(f"{API}/contracts", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in preflight.headers
    ours = client.options(f"{API}/contracts", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert ours.headers.get("access-control-allow-origin") == "http://localhost:5173"


# ---------- SQL injection ----------

INJECTIONS = ["' OR '1'='1", "'; DROP TABLE contracts; --", '" OR ""="', "1) OR (1=1", "%", "_", "\\",
              "%' UNION SELECT email FROM users --"]


@pytest.mark.parametrize("attack", INJECTIONS)
def test_search_boxes_treat_sql_as_plain_text(client: TestClient, db: Session, demo: User, attack: str):
    """Every search is a bound parameter, and % _ \\ are escaped for LIKE: an attack is just a word nobody wrote."""
    contracts_before = db.scalar(text("SELECT COUNT(*) FROM contracts"))
    stranger = make_user(db)
    for path in ["/contracts", "/documents", "/risks"]:
        theirs = client.get(API + path, params={"search": attack}, headers=auth(stranger))
        assert theirs.status_code == 200 and theirs.json()["total"] == 0, (path, attack)  # never someone else's rows
        own = client.get(API + path, params={"search": attack}, headers=auth(demo))
        assert own.status_code == 200, (path, attack, own.text[:200])
        # % and _ really appear in the demo data ("10% rent increase", "Office_lease.pdf"); the other attacks don't.
        if attack not in ("%", "_"):
            assert own.json()["total"] == 0, (path, attack)  # not "everything"
    semantic = client.get(f"{API}/contracts/search/semantic", params={"q": attack * 2}, headers=auth(stranger))
    assert semantic.status_code == 200 and semantic.json()["results"] == []
    assert db.scalar(text("SELECT COUNT(*) FROM contracts")) == contracts_before


@pytest.mark.parametrize(("path", "params"), [
    ("/contracts", {"sort_by": "title; DROP TABLE users"}),
    ("/contracts", {"order": "desc, (SELECT 1)"}),
    ("/contracts", {"status": "all' --"}),
    ("/contracts", {"contract_type": "rental' OR '1'='1"}),
    ("/contracts", {"page": "1 OR 1=1"}),
    ("/documents", {"contract_id": "1 OR 1=1"}),
    ("/reminders", {"status": "pending'--"}),
    ("/risks", {"contract_id": "0x1"}),
])
def test_filters_only_accept_their_own_values(client: TestClient, db: Session, path: str, params: dict):
    response = client.get(API + path, params=params, headers=auth(make_user(db)))
    assert response.status_code == 422 and response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("path", ["/contracts", "/documents", "/risks"])
@pytest.mark.parametrize("search", ["%", "_", "\\"])
def test_like_wildcards_match_only_themselves(client: TestClient, db: Session, path: str, search: str):
    """In SQL LIKE, % means "anything" and _ "any one character": unescaped, a search for % would return everything."""
    owner = make_user(db)
    for title in ("Loan at 9% interest", "Lease_2026", "Folder\\copy", "Office lease"):
        contract = make_contract(db, owner, title=title, risk_score=50)  # the Risks list shows analysed contracts only
        make_risk(db, contract)  # each list also searches the contract's title
        make_document(db, contract)
    found = client.get(API + path, params={"search": search}, headers=auth(owner)).json()
    assert found["total"] == 1, (path, search, found["total"])


# ---------- stored script text (XSS) ----------

SCRIPT = '<script>alert("x")</script><img src=x onerror=alert(1)>'


def test_script_text_is_stored_and_returned_as_plain_json(client: TestClient, db: Session):
    """The API keeps what was typed, exactly, and only ever answers JSON. The frontend shows it as text (React escapes
    it; frontend/src/test/noRawHtml.test.ts checks no component injects HTML)."""
    owner = make_user(db)
    headers = auth(owner)
    contract = client.post(f"{API}/contracts", json={"title": SCRIPT, "contract_type": "other", "counterparty": SCRIPT}, headers=headers)
    assert contract.status_code == 201
    cid = contract.json()["id"]
    reminder = client.post(f"{API}/reminders", json={"title": SCRIPT, "due_date": "2027-01-01", "description": SCRIPT}, headers=headers)
    chat = client.post(f"{API}/chat/sessions", json={"title": SCRIPT}, headers=headers)
    profile = client.patch(f"{API}/users/me", json={"full_name": SCRIPT[:100]}, headers=headers)
    for response in (contract, reminder, chat, profile):
        assert response.status_code in (200, 201), response.text[:200]
        assert response.headers["content-type"] == "application/json"
    read = client.get(f"{API}/contracts/{cid}", headers=headers)
    stored = read.json()["contract"]
    assert stored["title"] == SCRIPT and stored["counterparty"] == SCRIPT  # unchanged: not stripped, not doubled
    assert read.headers["content-type"] == "application/json"


@pytest.mark.parametrize("path", [f"/{SCRIPT}", f"/contracts/{SCRIPT}", f"/contracts?search={SCRIPT}&page={SCRIPT}"])
def test_error_answers_never_echo_input_as_html(client: TestClient, db: Session, path: str):
    response = client.get(API + path, headers=auth(make_user(db)))
    assert response.status_code in (404, 422)
    assert response.headers["content-type"] == "application/json"


def test_an_uploaded_file_name_with_script_or_header_tricks_is_kept_as_text(client: TestClient, db: Session, upload_dir: Path):
    owner = make_user(db)
    name = '<script>alert(1)</script>"; filename=evil.exe\r\nX-Injected: 1.pdf'
    files = {"file": (name, storage.pdf_bytes_for_tests(1), "application/pdf")}
    created = client.post(f"{API}/documents/upload", files=files, headers=auth(owner))
    assert created.status_code == 202, created.text[:200]
    download = client.get(f"{API}/documents/{created.json()['document_id']}/file", headers=auth(owner))
    disposition = download.headers["content-disposition"]
    assert disposition.startswith("inline; filename*=UTF-8''") and '"' not in disposition and "\r" not in disposition
    assert "x-injected" not in download.headers
    assert download.headers["x-content-type-options"] == "nosniff" and download.headers["content-type"] == "application/pdf"


# ---------- upload abuse ----------


def test_a_real_file_over_20_mb_is_refused_and_nothing_is_kept(client: TestClient, db: Session, upload_dir: Path):
    """T-DOC-02 with the real limit (the other tests lower it to stay fast)."""
    from app.core.config import get_settings

    owner = make_user(db)
    limit = get_settings().max_upload_mb * 1024 * 1024
    assert limit == 20 * 1024 * 1024
    big = storage.pdf_bytes_for_tests(1)
    big += b"%" + b"0" * (limit - len(big))  # one byte over the limit
    response = client.post(f"{API}/documents/upload", files={"file": ("big.pdf", big, "application/pdf")}, headers=auth(owner))
    assert response.status_code == 413 and response.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert list(upload_dir.iterdir()) == []
    assert db.scalar(select(Contract).where(Contract.user_id == owner.id)) is None


def test_a_pdf_with_scripts_inside_is_only_ever_served_as_a_download_of_that_pdf(client: TestClient, db: Session):
    """A PDF can carry JavaScript. ClauseWise never runs or renders it on the server (it only reads text), and serves
    it back as application/pdf with nosniff to its owner only, so the browser's PDF viewer (sandboxed) handles it."""
    from io import BytesIO

    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, TextStringObject

    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    script = DictionaryObject({NameObject("/S"): NameObject("/JavaScript"), NameObject("/JS"): TextStringObject("app.alert('hello');")})
    writer._root_object[NameObject("/OpenAction")] = writer._add_object(script)  # runs when a viewer opens the file
    buffer = BytesIO()
    writer.write(buffer)
    owner = make_user(db)
    created = client.post(f"{API}/documents/upload", files={"file": ("js.pdf", buffer.getvalue(), "application/pdf")}, headers=auth(owner))
    assert created.status_code == 202
    assert PdfReader(BytesIO(buffer.getvalue())).trailer["/Root"]["/OpenAction"]["/S"] == "/JavaScript"  # really in the file
    download = client.get(f"{API}/documents/{created.json()['document_id']}/file", headers=auth(owner))
    assert download.headers["content-type"] == "application/pdf" and download.headers["cache-control"] == "private, no-store"
    assert client.get(f"{API}/documents/{created.json()['document_id']}/file", headers=auth(make_user(db))).status_code == 404


# ---------- the lockout ----------


def test_the_lockout_cant_be_dodged_with_capitals_or_spaces(client: TestClient, db: Session):
    from app.core.security import hash_password

    user = make_user(db, email="lock.test@example.com", password_hash=hash_password("Right-pass-1"))
    db.commit()
    variants = ["lock.test@example.com", "LOCK.test@example.com", "Lock.Test@Example.COM", " lock.test@example.com ",
                "lock.test@EXAMPLE.com"]
    for email in variants:
        assert client.post(f"{API}/auth/login", json={"email": email, "password": "Wrong-pass-1"}).status_code == 401, email
    locked = client.post(f"{API}/auth/login", json={"email": user.email, "password": "Right-pass-1"})
    assert locked.status_code == 429


def test_the_lockout_counts_attempts_from_every_address(client: TestClient, db: Session):
    """Per email, not per IP: spreading the guesses over many machines doesn't give more tries."""
    from app.core.security import hash_password

    user = make_user(db, email="spread.test@example.com", password_hash=hash_password("Right-pass-1"))
    db.commit()
    for n in range(5):
        client.post(f"{API}/auth/login", json={"email": user.email, "password": "Wrong-pass-1"}, headers={"X-Forwarded-For": f"10.0.0.{n}"})
    assert client.post(f"{API}/auth/login", json={"email": user.email, "password": "Right-pass-1"}).status_code == 429


# ---------- security headers ----------


def test_every_answer_carries_the_security_headers(client: TestClient, db: Session):
    from app.main import SECURITY_HEADERS

    owner = make_user(db)
    created = client.post(f"{API}/documents/upload", files={"file": ("a.pdf", storage.pdf_bytes_for_tests(1), "application/pdf")},
                          headers=auth(owner))
    answers = {
        "public JSON": client.get(f"{API}/health"),
        "signed-in JSON": client.get(f"{API}/contracts", headers=auth(owner)),
        "an error": client.get(f"{API}/contracts/{MISSING}", headers=auth(owner)),
        "not signed in": client.get(f"{API}/contracts"),
        "too large, refused before reading": client.post(f"{API}/documents/upload", headers={**auth(owner), "Content-Length": str(10**9)}),
        "the PDF": client.get(f"{API}/documents/{created.json()['document_id']}/file", headers=auth(owner)),
    }
    for name, response in answers.items():
        for header, value in SECURITY_HEADERS.items():
            expected = "private, no-store" if (name, header) == ("the PDF", "Cache-Control") else value  # its own, stricter rule kept
            assert response.headers.get(header) == expected, (name, header, response.status_code)
