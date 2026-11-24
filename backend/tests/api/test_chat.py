"""Step 5.5 — the AI Assistant API (/api/v1/chat) with a scripted fake LLM."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import storage
from app.models import ChatMessage, ChatSession, Contract, User
from app.rag.llm import FakeLLM, LLMError
from app.services import chat as chat_service
from tests.api.test_processing import run_worker_until_idle, upload_sample
from tests.factories import auth, make_user

URL = "/api/v1/chat/sessions"
NOTICE = "How much notice must I give to end the tenancy?"
NOTICE_ANSWER = "You must give two (2) months' written notice [1]."


@pytest.fixture(autouse=True)
def upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "uploads"
    folder.mkdir()
    monkeypatch.setattr(storage, "upload_root", lambda: folder)
    return folder


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch) -> FakeLLM:
    fake = FakeLLM([NOTICE_ANSWER])
    monkeypatch.setattr(chat_service, "get_llm", lambda: fake)
    return fake


@pytest.fixture
def owner(client: TestClient, db: Session) -> User:
    user = make_user(db)
    upload_sample(client, user, "rental-agreement.pdf")
    upload_sample(client, user, "employment-offer.pdf")
    run_worker_until_idle(db)
    return user


def contract_id(db: Session, user: User, title: str) -> int:
    return db.scalar(select(Contract.id).where(Contract.user_id == user.id, Contract.title == title))


def new_chat(client: TestClient, user: User, **body) -> dict:
    response = client.post(URL, json=body, headers=auth(user))
    assert response.status_code == 201, response.text
    return response.json()


def ask(client: TestClient, user: User, chat_id: int, question: str):
    return client.post(f"{URL}/{chat_id}/messages", json={"content": question}, headers=auth(user))


def events(body: str) -> list[tuple[str, dict]]:
    out = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


# ---------- sessions ----------


def test_create_list_get_rename_delete(client: TestClient, db: Session, owner: User):
    lease = contract_id(db, owner, "Rental agreement")
    chat = new_chat(client, owner, scope="selected", contract_ids=[lease])
    assert (chat["title"], chat["scope"], chat["contract_ids"], chat["messages"], chat["message_count"]) == \
        ("New chat", "selected", [lease], [], 0)
    other = new_chat(client, owner, title="Everything")
    listed = client.get(URL, headers=auth(owner)).json()
    assert {c["id"] for c in listed} == {chat["id"], other["id"]}
    renamed = client.patch(f"{URL}/{chat['id']}", json={"title": "My lease"}, headers=auth(owner)).json()
    assert renamed["title"] == "My lease" and renamed["contract_ids"] == [lease]  # scope untouched
    widened = client.patch(f"{URL}/{chat['id']}", json={"scope": "all", "contract_ids": []}, headers=auth(owner)).json()
    assert (widened["scope"], widened["contract_ids"]) == ("all", [])
    assert client.delete(f"{URL}/{chat['id']}", headers=auth(owner)).status_code == 204
    assert client.get(f"{URL}/{chat['id']}", headers=auth(owner)).status_code == 404


@pytest.mark.parametrize(("body", "status", "code"), [
    ({"scope": "selected", "contract_ids": []}, 422, "VALIDATION_ERROR"),
    ({"scope": "all", "contract_ids": [1]}, 422, "VALIDATION_ERROR"),
    ({"scope": "selected", "contract_ids": [999_999]}, 404, "CONTRACT_NOT_FOUND"),
    ({"scope": "everything"}, 422, "VALIDATION_ERROR"),
    ({"scope": "all", "user_id": 1}, 422, "VALIDATION_ERROR"),  # the user comes from the token, never the body
])
def test_invalid_sessions(client: TestClient, owner: User, body: dict, status: int, code: str):
    response = client.post(URL, json=body, headers=auth(owner))
    assert response.status_code == status and response.json()["error"]["code"] == code


def test_other_users_cannot_see_or_use_a_chat(client: TestClient, db: Session, owner: User, llm: FakeLLM):
    chat = new_chat(client, owner)
    stranger = make_user(db)
    for method, path, body in [("GET", "", None), ("PATCH", "", {"title": "x"}), ("DELETE", "", None),
                               ("POST", "/messages", {"content": "rent?"}), ("POST", "/messages/stream", {"content": "rent?"})]:
        response = client.request(method, f"{URL}/{chat['id']}{path}", json=body, headers=auth(stranger))
        assert response.status_code == 404 and response.json()["error"]["code"] == "CHAT_NOT_FOUND"
    assert client.get(URL, headers=auth(stranger)).json() == []
    lease = contract_id(db, owner, "Rental agreement")
    response = client.post(URL, json={"scope": "selected", "contract_ids": [lease]}, headers=auth(stranger))
    assert response.status_code == 404  # can't build a chat on someone else's contract
    assert llm.calls == []


# ---------- asking ----------


def test_ask_saves_question_answer_and_sources(client: TestClient, db: Session, owner: User, llm: FakeLLM):
    chat = new_chat(client, owner)
    response = ask(client, owner, chat["id"], NOTICE)
    assert response.status_code == 201
    body = response.json()
    assert body["standalone_question"] == NOTICE  # the first question needs no rewriting
    user_msg, answer = body["user_message"], body["assistant_message"]
    assert (user_msg["role"], user_msg["content"]) == ("user", NOTICE)
    assert (answer["role"], answer["content"], answer["grounded"], answer["stopped"]) == ("assistant", NOTICE_ANSWER, True, False)
    (source,) = answer["sources"]
    assert source["index"] == 1 and source["contract_title"] == "Rental agreement" and source["file_name"] == "rental-agreement.pdf"
    assert "two (2) months' written notice" in source["snippet"] and 0 < source["score"] <= 1
    assert source["page_number"] == 2  # the passage spans pp. 1–2; the answer comes from page 2
    saved = client.get(f"{URL}/{chat['id']}", headers=auth(owner)).json()
    assert saved["title"] == NOTICE and saved["message_count"] == 2 and [m["role"] for m in saved["messages"]] == ["user", "assistant"]
    assert saved["messages"][1]["sources"] == answer["sources"]


def test_off_topic_is_answered_honestly_without_the_llm(client: TestClient, owner: User, llm: FakeLLM):
    chat = new_chat(client, owner)
    answer = ask(client, owner, chat["id"], "Who won the cricket match yesterday?").json()["assistant_message"]
    assert answer["grounded"] is False and answer["sources"] == [] and "couldn't find" in answer["content"]
    assert llm.calls == []


def test_scope_selected_searches_only_those_contracts(client: TestClient, db: Session, owner: User, llm: FakeLLM):
    offer = contract_id(db, owner, "Employment offer")
    chat = new_chat(client, owner, scope="selected", contract_ids=[offer])
    llm.answers = ["NOT_IN_DOCUMENTS"]
    answer = ask(client, owner, chat["id"], NOTICE).json()["assistant_message"]
    prompt = llm.calls[-1]["messages"][-1]["content"]
    assert "Rental agreement" not in prompt and "Employment offer" in prompt
    assert answer["grounded"] is False


def test_follow_up_is_rewritten_before_searching(client: TestClient, owner: User, llm: FakeLLM):
    chat = new_chat(client, owner)
    ask(client, owner, chat["id"], NOTICE)
    llm.answers = ["How much is the security deposit in the rental agreement?",  # the rewrite
                   "The security deposit is Rs. 1,50,000 [1]."]
    body = ask(client, owner, chat["id"], "And the deposit?").json()
    assert body["standalone_question"] == "How much is the security deposit in the rental agreement?"
    rewrite_call, answer_call = llm.calls[-2], llm.calls[-1]
    assert rewrite_call["messages"][-1]["content"] == "Question to rewrite: And the deposit?"
    assert [m["role"] for m in answer_call["messages"]] == ["user"]  # only sources + the rewritten question (no history)
    assert "QUESTION: How much is the security deposit in the rental agreement?" in answer_call["messages"][0]["content"]
    assert "Rs. 1,50,000" in body["assistant_message"]["sources"][0]["snippet"]
    assert body["user_message"]["content"] == "And the deposit?"  # the user's own words are saved


def test_a_complete_question_is_not_rewritten(client: TestClient, owner: User, llm: FakeLLM):
    chat = new_chat(client, owner)
    ask(client, owner, chat["id"], NOTICE)
    calls = len(llm.calls)
    ask(client, owner, chat["id"], "What is the monthly rent payable under the rental agreement?")
    assert len(llm.calls) == calls + 1  # one call: the answer, no rewrite


@pytest.mark.parametrize(("code", "status"), [("LLM_UNAVAILABLE", 503), ("LLM_MODEL_MISSING", 503), ("LLM_TIMEOUT", 504)])
def test_llm_failure_saves_nothing(client: TestClient, owner: User, llm: FakeLLM, code: str, status: int):
    chat = new_chat(client, owner)
    llm.error = LLMError(code, "Start Ollama")
    response = ask(client, owner, chat["id"], NOTICE)
    assert response.status_code == status and response.json()["error"] == {"code": code, "message": "Start Ollama", "details": None}
    assert client.get(f"{URL}/{chat['id']}", headers=auth(owner)).json()["message_count"] == 0  # ask again later


def test_question_validation(client: TestClient, owner: User):
    chat = new_chat(client, owner)
    for body in ({"content": "   "}, {"content": "x" * 2001}, {}):
        assert client.post(f"{URL}/{chat['id']}/messages", json=body, headers=auth(owner)).status_code == 422


# ---------- streaming ----------


def test_streamed_answer(client: TestClient, owner: User, llm: FakeLLM):
    chat = new_chat(client, owner)
    response = client.post(f"{URL}/{chat['id']}/messages/stream", json={"content": NOTICE}, headers=auth(owner))
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/event-stream")
    got = events(response.text)
    kinds = [k for k, _ in got]
    assert kinds[0] == "retrieved" and got[0][1]["source_count"] >= 1 and kinds[-1] == "done" and set(kinds[1:-1]) == {"token"}
    assert "".join(d["text"] for k, d in got if k == "token") == NOTICE_ANSWER
    done = got[-1][1]
    assert done["assistant_message"]["content"] == NOTICE_ANSWER and done["assistant_message"]["sources"][0]["index"] == 1
    saved = client.get(f"{URL}/{chat['id']}", headers=auth(owner)).json()  # the database session stayed usable while streaming
    assert saved["message_count"] == 2 and saved["messages"][1]["id"] == done["assistant_message"]["id"]


def test_stream_error_event(client: TestClient, owner: User, llm: FakeLLM):
    chat = new_chat(client, owner)
    llm.error = LLMError("LLM_UNAVAILABLE", "Start Ollama")
    got = events(client.post(f"{URL}/{chat['id']}/messages/stream", json={"content": NOTICE}, headers=auth(owner)).text)
    assert got[-1] == ("error", {"code": "LLM_UNAVAILABLE", "message": "Start Ollama"})
    assert client.get(f"{URL}/{chat['id']}", headers=auth(owner)).json()["message_count"] == 0


def test_stop_saves_the_partial_answer(db: Session, client: TestClient, owner: User):
    """Stop = the browser closes the connection = Python closes the generator. What was written is kept."""
    chat = new_chat(client, owner)
    stream = chat_service.ask_stream(db, owner, chat["id"], NOTICE, llm=FakeLLM(["You must give two (2) months' notice [1], and more"]),
                                     session_factory=lambda: Session(bind=db.get_bind(), join_transaction_mode="create_savepoint"))
    received = [next(stream) for _ in range(4)]  # retrieved + 3 tokens of 8 characters
    stream.close()
    assert received[0].startswith("event: retrieved")
    answer = db.scalars(select(ChatMessage).where(ChatMessage.session_id == chat["id"]).order_by(ChatMessage.id)).all()[-1]
    assert answer.stopped and answer.content == "You must give two (2) mo"
    assert answer.sources == [] and answer.grounded is False  # the [1] hadn't arrived yet


def test_stop_after_the_citation_keeps_it(db: Session, client: TestClient, owner: User):
    chat = new_chat(client, owner)
    stream = chat_service.ask_stream(db, owner, chat["id"], NOTICE, llm=FakeLLM(["Two (2) months [1]. More text that never arrives."]))
    for _ in range(4):  # retrieved + "Two (2) " "months [" "1]. More"
        next(stream)
    stream.close()
    answer = db.scalars(select(ChatMessage).where(ChatMessage.session_id == chat["id"]).order_by(ChatMessage.id)).all()[-1]
    assert answer.stopped and answer.grounded and [s.citation_index for s in answer.sources] == [1]


# ---------- feedback and history ----------


def test_feedback(client: TestClient, owner: User, llm: FakeLLM):
    chat = new_chat(client, owner)
    body = ask(client, owner, chat["id"], NOTICE).json()
    path = f"{URL}/{chat['id']}/messages/{body['assistant_message']['id']}/feedback"
    assert client.post(path, json={"feedback": "up"}, headers=auth(owner)).json()["feedback"] == "up"
    assert client.post(path, json={"feedback": None}, headers=auth(owner)).json()["feedback"] is None
    question = f"{URL}/{chat['id']}/messages/{body['user_message']['id']}/feedback"
    assert client.post(question, json={"feedback": "down"}, headers=auth(owner)).json()["error"]["code"] == "NOT_AN_ANSWER"
    other = new_chat(client, owner)
    wrong_chat = f"{URL}/{other['id']}/messages/{body['assistant_message']['id']}/feedback"
    assert client.post(wrong_chat, json={"feedback": "up"}, headers=auth(owner)).status_code == 404


def test_citations_survive_deleting_the_contract(client: TestClient, db: Session, owner: User, llm: FakeLLM):
    chat = new_chat(client, owner)
    ask(client, owner, chat["id"], NOTICE)
    lease = contract_id(db, owner, "Rental agreement")
    assert client.delete(f"/api/v1/contracts/{lease}", headers=auth(owner)).status_code == 204
    source = client.get(f"{URL}/{chat['id']}", headers=auth(owner)).json()["messages"][1]["sources"][0]
    assert source["contract_id"] is None and source["document_id"] is None  # links cleared…
    assert source["contract_title"] == "Rental agreement" and "written notice" in source["snippet"]  # …the citation stays readable


def test_deleting_the_account_deletes_its_chats(client: TestClient, db: Session, owner: User, llm: FakeLLM):
    chat = new_chat(client, owner)
    ask(client, owner, chat["id"], NOTICE)
    db.delete(db.get(User, owner.id))
    db.commit()
    assert db.get(ChatSession, chat["id"]) is None


# ---------- Stop through the real HTTP layer ----------


def test_response_closes_the_generator_when_the_client_disconnects():
    """Reproduces the live run: the server raises on the next write after the client has gone."""
    import anyio

    from app.api.v1.endpoints.chat import ClosingStreamingResponse

    closed, sent = [], []

    def slow_answer():
        try:
            for i in range(100):
                yield f"token {i}"
        finally:
            closed.append(True)

    async def receive():
        await anyio.sleep(10)
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.body" and len(sent) >= 2:
            raise OSError("client disconnected")  # what uvicorn does after the client closed the connection
        sent.append(message)

    async def run():
        response = ClosingStreamingResponse(slow_answer(), media_type="text/event-stream")
        try:
            await response({"type": "http", "asgi": {"spec_version": "2.4"}}, receive, send)
        except Exception:  # Starlette turns the OSError into ClientDisconnect
            pass
        return list(closed)  # checked NOW: at event-loop shutdown everything gets closed anyway, which is too late

    assert anyio.run(run) == [True]  # closed as soon as the response ended — this is what saves the partial answer


def test_closing_waits_for_the_token_being_written():
    """generator.close() fails while the generator is busy in another thread; _close_when_done waits for it."""
    import threading

    from app.api.v1.endpoints.chat import _close_when_done

    busy, release, closed = threading.Event(), threading.Event(), []

    def answer():
        try:
            busy.set()
            release.wait(5)  # the LLM is slowly writing this token
            yield "token"
            yield "never sent"
        finally:
            closed.append(True)

    gen = answer()
    worker = threading.Thread(target=lambda: next(gen))
    worker.start()
    busy.wait(5)
    closer = threading.Thread(target=_close_when_done, args=(gen, 5))
    closer.start()
    release.set()
    worker.join(5)
    closer.join(5)
    assert closed == [True]


def test_stop_is_saved_even_after_the_request_session_is_closed(db: Session, client: TestClient, owner: User):
    """The live 5.5 bug: by the time Stop was handled, the request's session was closed and its objects gone."""
    import gc

    chat = new_chat(client, owner)
    request_db = Session(bind=db.get_bind(), join_transaction_mode="create_savepoint")
    user = request_db.get(User, owner.id)
    stream = chat_service.ask_stream(request_db, user, chat["id"], NOTICE, llm=FakeLLM(["Two (2) months [1]. And more."]),
                                     session_factory=lambda: Session(bind=db.get_bind(), join_transaction_mode="create_savepoint"))
    for _ in range(3):
        next(stream)
    request_db.close()  # FastAPI closed the request's session first…
    del user
    gc.collect()  # …and its objects were garbage-collected
    stream.close()  # then the Stop is handled
    saved = db.scalars(select(ChatMessage).where(ChatMessage.session_id == chat["id"]).order_by(ChatMessage.id)).all()
    assert [m.role.value for m in saved] == ["user", "assistant"] and saved[1].stopped and saved[1].content == "Two (2) months ["


def test_stream_stops_when_the_client_is_gone():
    """The server is not told about a closed connection (writes are just dropped), so the stream must ask."""
    import anyio

    from app.api.v1.endpoints.chat import stop_aware

    produced, closed = [], []

    def answer():
        try:
            for i in range(1000):
                produced.append(i)
                yield f"token {i}"
        finally:
            closed.append(True)

    class GoneAfterTwo:
        checks = 0

        async def is_disconnected(self) -> bool:
            self.checks += 1
            return self.checks >= 2

    async def run():
        return [e async for e in stop_aware(answer(), GoneAfterTwo())]

    assert anyio.run(run) == ["token 0", "token 1"] and len(produced) == 2 and closed == [True]  # no wasted tokens


@pytest.mark.parametrize(("question", "follow_up"), [
    ("And the deposit?", True), ("What about it?", True), ("Rent?", True), ("Does that apply to me too?", True),
    ("Who won the cricket match yesterday?", False), ("What is the monthly rent payable under the lease?", False),
])
def test_which_questions_are_rewritten(question: str, follow_up: bool):
    assert chat_service.looks_like_follow_up(question) is follow_up


def test_stop_during_a_refusal_never_saves_the_code(db: Session, client: TestClient, owner: User):
    """Found live in 7.6: Stop while llama3 was writing NOT_IN_DOCUMENTS saved those letters as the answer."""
    chat = new_chat(client, owner)
    stream = chat_service.ask_stream(db, owner, chat["id"], NOTICE, llm=FakeLLM(["NOT_IN_DOCUMENTS and more text"]),
                                     session_factory=lambda: Session(bind=db.get_bind(), join_transaction_mode="create_savepoint"))
    for _ in range(2):  # retrieved, then the text after the held-back code
        next(stream)
    stream.close()
    answer = db.scalars(select(ChatMessage).where(ChatMessage.session_id == chat["id"]).order_by(ChatMessage.id)).all()[-1]
    assert answer.stopped and "NOT_IN_DOCUMENTS" not in answer.content


# ---------- step 8.2: the remaining failure paths ----------


@pytest.mark.parametrize("rewrite", ["", "NOT_IN_DOCUMENTS", "x" * 301])
def test_a_useless_rewrite_falls_back_to_the_users_question(client: TestClient, owner: User, llm: FakeLLM, rewrite: str):
    chat = new_chat(client, owner)
    ask(client, owner, chat["id"], NOTICE)
    llm.answers = [rewrite, "The security deposit is Rs. 1,50,000 [1]."]
    assert ask(client, owner, chat["id"], "And the deposit?").json()["standalone_question"] == "And the deposit?"


def test_stop_after_the_chat_was_deleted_saves_nothing(db: Session, client: TestClient, owner: User):
    chat = new_chat(client, owner)
    stream = chat_service.ask_stream(db, owner, chat["id"], NOTICE, llm=FakeLLM([NOTICE_ANSWER]),
                                     session_factory=lambda: Session(bind=db.get_bind(), join_transaction_mode="create_savepoint"))
    next(stream), next(stream)
    assert client.delete(f"{URL}/{chat['id']}", headers=auth(owner)).status_code == 204  # deleted in another tab
    stream.close()  # no crash
    assert db.scalars(select(ChatMessage).where(ChatMessage.session_id == chat["id"])).all() == []


def test_a_stopped_answer_that_cant_be_saved_is_logged_not_raised(db: Session, client: TestClient, owner: User,
                                                                  caplog: pytest.LogCaptureFixture):
    def database_gone():
        raise RuntimeError("Lost connection to MySQL server")

    chat = new_chat(client, owner)
    stream = chat_service.ask_stream(db, owner, chat["id"], NOTICE, llm=FakeLLM([NOTICE_ANSWER]), session_factory=database_gone)
    next(stream), next(stream)
    stream.close()  # must not raise inside the server
    assert f"Could not save a stopped answer in chat {chat['id']}" in caplog.text
