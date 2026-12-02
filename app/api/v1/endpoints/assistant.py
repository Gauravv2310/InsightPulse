"""Owner-scoped grounded assistant conversations."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.conversation import Conversation, Message
from app.models.dataset import Dataset
from app.models.user import User, Workspace
from app.schemas.assistant import (
    AssistantAsk,
    AssistantTurnRead,
    ConversationCreate,
    ConversationDetail,
    ConversationRead,
    MessageRead,
)
from app.services.assistant import AssistantProviderError, answer_question

router = APIRouter(tags=["assistant"])


def _owned_workspace(db: Session, workspace_id: UUID, user: User) -> Workspace:
    workspace = db.scalar(
        select(Workspace).where(Workspace.id == workspace_id, Workspace.owner_id == user.id)
    )
    if workspace is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return workspace


def _owned_conversation(db: Session, conversation_id: UUID, user: User) -> Conversation:
    conversation = db.scalar(
        select(Conversation)
        .join(Workspace, Conversation.workspace_id == Workspace.id)
        .where(Conversation.id == conversation_id, Workspace.owner_id == user.id)
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


@router.post(
    "/workspaces/{workspace_id}/assistant/conversations",
    response_model=ConversationRead,
    status_code=201,
)
def create_conversation(
    workspace_id: UUID,
    request: ConversationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Conversation:
    _owned_workspace(db, workspace_id, user)
    if request.dataset_id is not None and db.scalar(
        select(Dataset.id).where(
            Dataset.id == request.dataset_id, Dataset.workspace_id == workspace_id
        )
    ) is None:
        raise HTTPException(status_code=404, detail="Dataset not found in this workspace")
    conversation = Conversation(
        workspace_id=workspace_id, user_id=user.id, dataset_id=request.dataset_id
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


@router.get(
    "/workspaces/{workspace_id}/assistant/conversations",
    response_model=list[ConversationRead],
)
def list_conversations(
    workspace_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Conversation]:
    _owned_workspace(db, workspace_id, user)
    return list(
        db.scalars(
            select(Conversation)
            .where(Conversation.workspace_id == workspace_id, Conversation.user_id == user.id)
            .order_by(Conversation.updated_at.desc(), Conversation.id)
        )
    )


@router.get("/assistant/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ConversationDetail:
    conversation = _owned_conversation(db, conversation_id, user)
    messages = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at, Message.id)
        )
    )
    return ConversationDetail.model_validate(
        {**ConversationRead.model_validate(conversation).model_dump(), "messages": messages}
    )


@router.post(
    "/assistant/conversations/{conversation_id}/messages",
    response_model=AssistantTurnRead,
)
def send_message(
    conversation_id: UUID,
    request: AssistantAsk,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> AssistantTurnRead:
    conversation = _owned_conversation(db, conversation_id, user)
    history_messages = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(10)
        )
    )
    history = [
        {"role": message.role, "content": message.content[:1500]}
        for message in reversed(history_messages)
        if message.role in {"user", "assistant"}
    ]
    try:
        answer, citations, provenance = answer_question(
            db,
            settings=settings,
            workspace_id=conversation.workspace_id,
            dataset_id=conversation.dataset_id,
            question=request.question.strip(),
            history=history,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Conversation dataset is unavailable") from exc
    except AssistantProviderError as exc:
        status_code = 503 if "not configured" in str(exc) else 502
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc

    message_time = datetime.now(timezone.utc)
    user_message = Message(
        conversation_id=conversation.id,
        role="user",
        content=request.question.strip(),
        created_at=message_time,
        updated_at=message_time,
    )
    assistant_message = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=answer.answer,
        created_at=message_time + timedelta(milliseconds=1),
        updated_at=message_time + timedelta(milliseconds=1),
        metadata_json={
            "provider": answer.provider,
            "model": answer.model,
            "provenance": provenance,
            "recommendations": answer.recommendations,
            "citations": [citation.model_dump(mode="json") for citation in citations],
        },
    )
    conversation.updated_at = datetime.now(timezone.utc)
    db.add_all([user_message, assistant_message])
    db.commit()
    db.refresh(user_message)
    db.refresh(assistant_message)
    return AssistantTurnRead(
        conversation_id=conversation.id,
        answer=answer.answer,
        recommendations=answer.recommendations,
        citations=citations,
        provider=answer.provider,
        model=answer.model,
        provenance=provenance,
        user_message=user_message,
        assistant_message=assistant_message,
    )
