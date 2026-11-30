"""
AI Assistant — /api/v1/chat (step 5.5)

    GET    /chat/sessions                                  my chats, most recent first          → 200
    POST   /chat/sessions                                  {title?, scope, contract_ids[]}      → 201
    GET    /chat/sessions/{id}                             chat + messages + sources            → 200
    PATCH  /chat/sessions/{id}                             rename / change scope                → 200
    DELETE /chat/sessions/{id}                                                                  → 204
    POST   /chat/sessions/{id}/messages                    ask; the whole answer at once        → 201
    POST   /chat/sessions/{id}/messages/stream             ask; the answer as it is written     → 200 text/event-stream
    POST   /chat/sessions/{id}/messages/{msg_id}/feedback  {feedback: up | down | null}         → 200

Server-Sent Events (SSE): one long HTTP response in which the server writes small "event:" /
"data:" blocks as they happen. The browser reads them with fetch() + a stream reader; closing the
connection is how the user's Stop button works.
"""

import logging
import time
from collections.abc import AsyncIterator, Iterator
from typing import Annotated

import anyio
from fastapi import APIRouter, Path, Request, Response, status
from fastapi.responses import StreamingResponse
from starlette.concurrency import iterate_in_threadpool, run_in_threadpool

from app.api.deps import CurrentUser, DbSession, SessionFactory
from app.core.rate_limit import rate_limit
from app.schemas.chat import AskRequest, AskResult, FeedbackRequest, MessageOut, SessionCreate, SessionOut, SessionRow, SessionUpdate
from app.services import chat as service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["AI Assistant"])
SessionId = Annotated[int, Path(gt=0)]
LLM_ERRORS = {503: {"description": "The AI model isn't available (LLM_UNAVAILABLE, LLM_MODEL_MISSING, LLM_NOT_CONFIGURED…)"},
              504: {"description": "The AI model took too long (LLM_TIMEOUT)"}}


def _close_when_done(generator: Iterator[str], wait_seconds: float = 120) -> None:
    """Close the generator (runs its `finally`). If a token is being produced right now, wait for it first."""
    deadline = time.monotonic() + wait_seconds
    while True:
        try:
            generator.close()
            return
        except ValueError:  # "generator already executing": the LLM is still writing the current token
            if time.monotonic() > deadline:
                return
            time.sleep(0.05)


async def stop_aware(generator: Iterator[str], request: Request | None = None) -> AsyncIterator[str]:
    """Pass the events on; after each one, stop early if the client has gone (some servers drop writes silently)."""
    async for event in iterate_in_threadpool(generator):
        yield event
        if request is not None and await request.is_disconnected():
            logger.info("Client disconnected during a streamed answer: stopping")
            return


class ClosingStreamingResponse(StreamingResponse):
    """
    A StreamingResponse that ALWAYS closes the answer generator when the response ends — normally, because
    the client disconnected (Stop), or because the request was cancelled. Closing it runs
    service.ask_stream's `finally`, which saves the partial answer with stopped = true.

    Why not rely on the generator's own clean-up? Found in the 5.5 live run: when the client goes, the
    server raises on the next write and simply stops pulling from the stream; neither the async wrapper
    nor the generator in its worker thread is closed until garbage collection — so nothing was saved,
    and the request never finished.
    """

    def __init__(self, generator: Iterator[str], request: Request | None = None, **kwargs):
        self._answer = generator
        super().__init__(stop_aware(generator, request), **kwargs)

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            with anyio.CancelScope(shield=True):
                await run_in_threadpool(_close_when_done, self._answer)


@router.get("/sessions", response_model=list[SessionRow], summary="My chats, most recent first")
def list_sessions(user: CurrentUser, db: DbSession) -> list[dict]:
    return service.list_sessions(db, user)


@router.post("/sessions", response_model=SessionOut, status_code=status.HTTP_201_CREATED, summary="Start a chat")
def create_session(body: SessionCreate, user: CurrentUser, db: DbSession) -> dict:
    return service.create_session(db, user, body)


@router.get("/sessions/{session_id}", response_model=SessionOut, summary="A chat with its messages and sources")
def get_session(session_id: SessionId, user: CurrentUser, db: DbSession) -> dict:
    return service.session_out(db, service.get_owned(db, user, session_id))


@router.patch("/sessions/{session_id}", response_model=SessionOut, summary="Rename a chat or change its contracts")
def update_session(session_id: SessionId, body: SessionUpdate, user: CurrentUser, db: DbSession) -> dict:
    return service.update_session(db, user, session_id, body)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a chat")
def delete_session(session_id: SessionId, user: CurrentUser, db: DbSession) -> Response:
    service.delete_session(db, user, session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/sessions/{session_id}/messages", response_model=AskResult, status_code=status.HTTP_201_CREATED,
             summary="Ask a question (whole answer)", responses=LLM_ERRORS, dependencies=[rate_limit("ai")])
def ask(session_id: SessionId, body: AskRequest, user: CurrentUser, db: DbSession) -> dict:
    """Answers only from this chat's contracts, with [n] citations. If nothing relevant is found the answer
    says so (grounded = false) instead of guessing."""
    return service.ask(db, user, session_id, body.content)


@router.post("/sessions/{session_id}/messages/stream", summary="Ask a question (streamed answer)", dependencies=[rate_limit("ai")],
             responses={200: {"content": {"text/event-stream": {}},
                              "description": "Events: retrieved {source_count} → token {text}… → done {user_message, "
                                             "assistant_message}, or error {code, message}. Close the connection to stop."}})
def ask_stream(session_id: SessionId, body: AskRequest, request: Request, user: CurrentUser, db: DbSession,
               new_session: SessionFactory) -> StreamingResponse:
    service.get_owned(db, user, session_id)  # a wrong id is a normal 404, not a stream
    stream = service.ask_stream(db, user, session_id, body.content, session_factory=new_session)
    return ClosingStreamingResponse(stream, request, media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})  # no proxy buffering


@router.post("/sessions/{session_id}/messages/{message_id}/feedback", response_model=MessageOut, summary="👍 / 👎 an answer")
def feedback(session_id: SessionId, message_id: Annotated[int, Path(gt=0)], body: FeedbackRequest, user: CurrentUser,
             db: DbSession) -> dict:
    return service.set_feedback(db, user, session_id, message_id, body.feedback)
