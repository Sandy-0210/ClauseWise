"""AI Assistant (chat) schemas — step 5.5."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.enums import ChatRole, ChatScope, Feedback
from app.schemas.common import UtcDateTime

ChatTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
ContractIds = Annotated[list[Annotated[int, Field(gt=0)]], Field(max_length=50)]


class SourceOut(BaseModel):
    index: int = Field(description="The number used in the answer, e.g. 1 for [1]")
    contract_id: int | None = Field(description="null if the contract was deleted later (the citation itself is kept)")
    contract_title: str
    document_id: int | None
    file_name: str
    page_number: int
    snippet: str = Field(description="The exact passage the answer used, so the user can check it")
    score: float | None = Field(description="Retrieval similarity 0–1")


class MessageOut(BaseModel):
    id: int
    role: ChatRole
    content: str
    sources: list[SourceOut]
    grounded: bool = Field(description="false = no supporting passage: the assistant said so, or answered without a citation")
    stopped: bool = Field(description="The user pressed Stop; the answer is incomplete")
    feedback: Feedback | None
    latency_ms: int | None
    created_at: UtcDateTime


class SessionRow(BaseModel):
    id: int
    title: str
    scope: ChatScope
    contract_ids: list[int]
    message_count: int
    created_at: UtcDateTime
    updated_at: UtcDateTime


class SessionOut(SessionRow):
    messages: list[MessageOut]


class SessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"scope": "selected", "contract_ids": [101]}]})

    title: ChatTitle | None = Field(default=None, description="Default: the first question")
    scope: ChatScope = ChatScope.ALL
    contract_ids: ContractIds = Field(default_factory=list, description="Required (1–50) when scope is 'selected'; must be empty for 'all'")


class SessionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: ChatTitle | None = None
    scope: ChatScope | None = None
    contract_ids: ContractIds | None = None


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"content": "How much notice do I need to give to leave?"}]})

    content: Question


class AskResult(BaseModel):
    user_message: MessageOut
    assistant_message: MessageOut
    standalone_question: str = Field(description="The question as searched: a follow-up like 'and the deposit?' rewritten in full")


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feedback: Feedback | None = Field(description="up, down, or null to remove it")
