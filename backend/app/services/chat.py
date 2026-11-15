"""
AI Assistant chats (step 5.5): sessions, questions and answers, streaming with Stop, feedback.

- A chat has a scope: all my contracts, or selected ones. The search (5.3) never leaves that scope
  and never leaves the user's own documents.
- Follow-ups: "and the deposit?" means nothing to the search on its own. With earlier turns, a
  short or pronoun-y question is first rewritten by the LLM into a full question
  ("How much is the security deposit in the rental agreement?"), and THAT is searched and answered.
  The history is used only for the rewrite: given to the answering step too, it distracted the
  small local model (live in 5.5, a question about a non-compete was refused after a lease chat).
- Saving: the question and the answer are saved together, with copies of the cited passages
  (chat_message_sources), so the history stays readable even after a document is deleted.
- If the LLM fails, nothing is saved and the user can simply ask again. If the user presses Stop
  while an answer streams, the partial answer is saved with stopped = true and only the sources
  whose [n] made it into the text.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import ChatMessage, ChatMessageSource, ChatSession, Contract, DocumentPage, User
from app.models.enums import ChatRole, ChatScope, Feedback
from app.rag.answer import NOT_FOUND_ANSWER, Answer, cite, could_be_refusal, stream_answer
from app.rag.answer import answer as rag_answer
from app.rag.llm import LLM, LLMError, get_llm
from app.rag.retrieval import Retrieval, Source, coverage
from app.rag.vector_store import VectorStoreUnavailable
from app.schemas.chat import SessionCreate, SessionUpdate

logger = logging.getLogger(__name__)

NOT_FOUND = AppError(404, "CHAT_NOT_FOUND", "Chat not found.")
DEFAULT_TITLE = "New chat"
HISTORY_MESSAGES = 4  # the last two question/answer pairs go back to the LLM
FOLLOW_UP_WORDS = {"it", "its", "that", "this", "those", "these", "they", "them", "there", "he", "she", "and", "also", "same",
                   "what about", "how about", "then", "else", "other", "another", "more"}
REWRITE_PROMPT = ("Rewrite the user's last question so it can be understood without the conversation. Keep its meaning, names "
                  "and numbers. If it is already complete, return it unchanged. Reply with the question only, nothing else.")


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def _field_error(field: str, message: str, code: str = "VALIDATION_ERROR", status: int = 422) -> AppError:
    return AppError(status, code, message, [{"field": field, "location": "body", "message": message}])


def llm_error(exc: LLMError | VectorStoreUnavailable) -> AppError:
    """LLM / index problems as HTTP errors: 504 for a timeout, 503 for everything else (the service is unavailable)."""
    return AppError(504 if exc.code == "LLM_TIMEOUT" else 503, exc.code, exc.message)


# ---------- sessions ----------


def get_owned(db: Session, user: User, session_id: int) -> ChatSession:
    session = db.scalar(select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user.id))
    if session is None:
        raise NOT_FOUND
    return session


def _owned_contracts(db: Session, user: User, ids: list[int]) -> list[Contract]:
    wanted = list(dict.fromkeys(ids))
    found = db.scalars(select(Contract).where(Contract.id.in_(wanted), Contract.user_id == user.id)).all()
    if len(found) != len(wanted):
        raise _field_error("contract_ids", "One or more of these contracts don't exist (or aren't yours).", "CONTRACT_NOT_FOUND", 404)
    return sorted(found, key=lambda c: wanted.index(c.id))


def _check_scope(scope: ChatScope, ids: list[int]) -> None:
    if scope == ChatScope.SELECTED and not ids:
        raise _field_error("contract_ids", "Choose at least one contract, or use scope 'all'.")
    if scope == ChatScope.ALL and ids:
        raise _field_error("contract_ids", "Leave contract_ids empty when the scope is 'all'.")


def session_row(db: Session, session: ChatSession) -> dict:
    count = db.scalar(select(func.count()).select_from(ChatMessage).where(ChatMessage.session_id == session.id))
    return {"id": session.id, "title": session.title, "scope": session.scope, "contract_ids": [c.id for c in session.contracts],
            "message_count": count, "created_at": session.created_at, "updated_at": session.updated_at}


def message_out(message: ChatMessage) -> dict:
    return {"id": message.id, "role": message.role, "content": message.content, "grounded": message.grounded,
            "stopped": message.stopped, "feedback": message.feedback, "latency_ms": message.latency_ms, "created_at": message.created_at,
            "sources": [{"index": s.citation_index, "contract_id": s.contract_id, "contract_title": s.contract_title,
                         "document_id": s.document_id, "file_name": s.file_name, "page_number": s.page_number, "snippet": s.snippet,
                         "score": float(s.relevance_score) if s.relevance_score is not None else None} for s in message.sources]}


def session_out(db: Session, session: ChatSession) -> dict:
    return {**session_row(db, session), "messages": [message_out(m) for m in session.messages]}


def list_sessions(db: Session, user: User) -> list[dict]:
    sessions = db.scalars(select(ChatSession).where(ChatSession.user_id == user.id)
                          .order_by(ChatSession.updated_at.desc(), ChatSession.id.desc())).all()
    return [session_row(db, s) for s in sessions]


def create_session(db: Session, user: User, data: SessionCreate) -> dict:
    _check_scope(data.scope, data.contract_ids)
    session = ChatSession(user_id=user.id, title=data.title or DEFAULT_TITLE, scope=data.scope,
                          contracts=_owned_contracts(db, user, data.contract_ids) if data.contract_ids else [])
    db.add(session)
    db.commit()
    db.refresh(session)
    return session_out(db, session)


def update_session(db: Session, user: User, session_id: int, data: SessionUpdate) -> dict:
    session = get_owned(db, user, session_id)
    if data.title is not None:
        session.title = data.title
    if data.scope is not None or data.contract_ids is not None:
        scope = data.scope or session.scope
        ids = data.contract_ids if data.contract_ids is not None else ([] if scope == ChatScope.ALL else [c.id for c in session.contracts])
        _check_scope(scope, ids)
        session.scope, session.contracts = scope, _owned_contracts(db, user, ids) if ids else []
    db.commit()
    db.refresh(session)
    return session_out(db, session)


def delete_session(db: Session, user: User, session_id: int) -> None:
    db.delete(get_owned(db, user, session_id))  # messages and sources go with it (ON DELETE CASCADE)
    db.commit()


# ---------- asking ----------


def history(session: ChatSession) -> list[dict]:
    """The last turns as LLM messages (answers shortened: the sources are searched again anyway)."""
    turns = [m for m in session.messages if m.role in (ChatRole.USER, ChatRole.ASSISTANT) and m.content][-HISTORY_MESSAGES:]
    return [{"role": m.role.value, "content": m.content[:600]} for m in turns]


def looks_like_follow_up(question: str) -> bool:
    """Only clear follow-ups are rewritten: very short ones, or with "it / that / and / what about"… A complete
    question is left alone — live in 5.5 a rewrite turned "Who won the cricket match yesterday?" into
    "…between India and Australia…", inventing details."""
    lowered = f" {question.lower()} "
    words = re.findall(r"[a-z']+", lowered)
    return len(words) <= 4 or any(f" {w} " in lowered for w in FOLLOW_UP_WORDS)


def standalone_question(llm: LLM, turns: list[dict], question: str) -> str:
    """'and the deposit?' → 'How much is the security deposit?' — only when there is history and it looks like a follow-up."""
    if not turns or not looks_like_follow_up(question):
        return question
    rewritten = llm.generate(REWRITE_PROMPT, [*turns, {"role": "user", "content": f"Question to rewrite: {question}"}]).strip()
    rewritten = rewritten.strip('"\'“”').splitlines()[0].strip() if rewritten else ""
    if not rewritten or len(rewritten) > 300 or "NOT_IN_DOCUMENTS" in rewritten:
        return question
    return rewritten


def scope_ids(session: ChatSession) -> list[int] | None:
    return None if session.scope == ChatScope.ALL else [c.id for c in session.contracts]


def cited_page(db: Session, source: Source, answer_text: str) -> int:
    """A passage can span two pages (a sentence crossing the page break). Cite the page whose text best matches
    the answer — found live in 5.5: the notice clause on p. 2 was cited as p. 1, the first page of its chunk."""
    if source.page_start == source.page_end:
        return source.page_start
    pages = db.scalars(select(DocumentPage).where(DocumentPage.document_id == source.document_id,
                                                  DocumentPage.page_number.between(source.page_start, source.page_end))).all()
    scored = [(coverage(answer_text, [p.text]), -p.page_number, p.page_number) for p in pages]
    return max(scored)[2] if scored else source.page_start


def _save(db: Session, session: ChatSession, question: str, text: str, *, grounded: bool, cited: list[tuple[int, Source]],
          latency_ms: int | None, stopped: bool = False) -> tuple[ChatMessage, ChatMessage]:
    asked = ChatMessage(session_id=session.id, role=ChatRole.USER, content=question, grounded=True)
    reply = ChatMessage(session_id=session.id, role=ChatRole.ASSISTANT, content=text, grounded=grounded, stopped=stopped,
                        latency_ms=latency_ms)
    reply.sources = [ChatMessageSource(chunk_id=s.chunk_id, document_id=s.document_id, contract_id=s.contract_id, citation_index=n,
                                       contract_title=s.contract_title[:255], file_name=s.file_name[:255],
                                       page_number=cited_page(db, s, text), snippet=s.content,
                                       relevance_score=round(max(0.0, min(1.0, s.similarity)), 4))
                     for n, s in cited]
    db.add_all([asked, reply])
    if session.title == DEFAULT_TITLE:
        session.title = question[:80] + ("…" if len(question) > 80 else "")
    session.updated_at = now()
    db.flush()
    reply.created_at = asked.created_at  # same second; the id keeps the order
    db.commit()
    db.refresh(asked)
    db.refresh(reply)
    return asked, reply


def ask(db: Session, user: User, session_id: int, question: str, *, llm: LLM | None = None) -> dict:
    session = get_owned(db, user, session_id)
    try:
        model = llm or get_llm()
        turns = history(session)
        searched = standalone_question(model, turns, question)
        result: Answer = rag_answer(db, user.id, searched, scope_ids(session), llm=model)
    except (LLMError, VectorStoreUnavailable) as exc:
        db.rollback()
        raise llm_error(exc) from None
    asked, reply = _save(db, session, question, result.text, grounded=result.grounded, cited=result.sources,
                         latency_ms=result.latency_ms)
    return {"user_message": message_out(asked), "assistant_message": message_out(reply), "standalone_question": searched}


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def ask_stream(db: Session, user: User, session_id: int, question: str, *, llm: LLM | None = None,
               session_factory=None) -> Iterator[str]:
    """
    Server-Sent Events: `retrieved {source_count}` → `token {text}`… → `done {user_message, assistant_message}`,
    or `error {code, message}`. If the client disconnects (Stop), Python closes this generator at a
    `yield` (GeneratorExit) and the `finally` saves what was written so far.
    """
    session = get_owned(db, user, session_id)  # 404 before the stream starts
    started = now()
    pieces: list[str] = []
    retrieval: Retrieval | None = None
    finished = failed = False
    try:
        model = llm or get_llm()
        turns = history(session)
        searched = standalone_question(model, turns, question)
        for kind, value in stream_answer(db, user.id, searched, scope_ids(session), llm=model):
            if kind == "retrieved":
                retrieval = value
                yield sse("retrieved", {"source_count": len(value.sources), "standalone_question": searched})
            elif kind == "token":
                pieces.append(value)
                yield sse("token", {"text": value})
            else:
                result: Answer = value
                asked, reply = _save(db, session, question, result.text, grounded=result.grounded, cited=result.sources,
                                     latency_ms=result.latency_ms)
                finished = True
                yield sse("done", {"user_message": message_out(asked), "assistant_message": message_out(reply)})
    except (LLMError, VectorStoreUnavailable) as exc:
        failed = True
        db.rollback()
        yield sse("error", {"code": exc.code, "message": exc.message})
    finally:
        if not finished and not failed:  # the user pressed Stop (or the connection dropped)
            text = "".join(pieces)
            if could_be_refusal(text):  # stopped while the model was writing its refusal code: save the friendly sentence
                text = NOT_FOUND_ANSWER
            cited = cite(text, retrieval.sources)[1] if retrieval and retrieval.grounded else []
            latency = int((now() - started).total_seconds() * 1000)
            try:
                # Its own database session: by now the request's session may already be closed (found live in 5.5).
                with (session_factory or (lambda: db))() as own:
                    chat = own.get(ChatSession, session_id)
                    if chat is not None:  # deleted meanwhile → nothing to save
                        _save(own, chat, question, cite(text, retrieval.sources)[0] if cited else text, grounded=bool(cited),
                              cited=cited, latency_ms=latency, stopped=True)
                        logger.info("Saved a stopped answer in chat %d (%d characters)", session_id, len(text))
            except Exception:  # never let saving a partial answer crash the server
                logger.exception("Could not save a stopped answer in chat %d", session_id)


def set_feedback(db: Session, user: User, session_id: int, message_id: int, feedback: Feedback | None) -> dict:
    session = get_owned(db, user, session_id)
    message = db.scalar(select(ChatMessage).where(ChatMessage.id == message_id, ChatMessage.session_id == session.id))
    if message is None:
        raise AppError(404, "MESSAGE_NOT_FOUND", "Message not found.")
    if message.role != ChatRole.ASSISTANT:
        raise AppError(409, "NOT_AN_ANSWER", "Feedback can only be given on the assistant's answers.")
    message.feedback = feedback
    db.commit()
    db.refresh(message)
    return message_out(message)
