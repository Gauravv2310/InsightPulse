"""Grounded assistant conversation and citation schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    dataset_id: UUID | None = None


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    dataset_id: UUID | None
    created_at: datetime
    updated_at: datetime


class AssistantAsk(BaseModel):
    question: str = Field(min_length=3, max_length=1200)


class CitationRead(BaseModel):
    review_id: UUID
    dataset_id: UUID
    dataset_name: str
    quote: str
    sentiment: str | None
    aspects: list[str]


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: str
    content: str
    metadata_json: dict | None
    created_at: datetime


class ConversationDetail(ConversationRead):
    messages: list[MessageRead]


class AssistantTurnRead(BaseModel):
    conversation_id: UUID
    answer: str
    recommendations: list[str]
    citations: list[CitationRead]
    provider: str
    model: str | None
    provenance: str
    user_message: MessageRead
    assistant_message: MessageRead
