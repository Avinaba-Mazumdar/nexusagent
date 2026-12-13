"""Chat History endpoints for Google-authenticated users."""

from typing import Annotated
from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config import settings
from app.core.auth import get_current_user
from app.core.security_guardrails import detect_prompt_injection, scrub_sensitive_information
from app.db.models import (
    ChatConversationDetailWire,
    ChatConversationWire,
    ChatHistoryResponseWire,
    ChatMessageWire,
    MessageFeedbackRequestWire,
    MessageFeedbackResponseWire,
    SuccessResponse,
    User,
)
from app.db.neon import NeonDatabase, get_db

router = APIRouter(prefix="/chat", tags=["Chat History"])


def ensure_google_user(current_user: User) -> None:
    """Enforce that chat history is strictly gated to verified non-guest Google accounts."""
    if current_user.is_guest:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chat history is exclusively available for authenticated Google accounts.",
        )


@router.get("/history", response_model=ChatHistoryResponseWire)
async def list_chat_history(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[NeonDatabase, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    """List persistent conversations for authenticated Google user."""
    ensure_google_user(current_user)
    conversations = await db.list_conversations(current_user.id, limit=limit)
    return ChatHistoryResponseWire(
        conversations=[ChatConversationWire.model_validate(c) for c in conversations]
    )


@router.get("/history/{conversation_id}", response_model=ChatConversationDetailWire)
async def get_chat_conversation(
    conversation_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[NeonDatabase, Depends(get_db)],
):
    """Fetch complete message history for a conversation."""
    ensure_google_user(current_user)
    conv, messages = await db.get_conversation_with_messages(current_user.id, conversation_id)
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or unauthorized.",
        )

    return ChatConversationDetailWire(
        conversation=ChatConversationWire.model_validate(conv),
        messages=[ChatMessageWire.model_validate(m) for m in messages],
    )


@router.delete("/history/{conversation_id}", response_model=SuccessResponse)
async def delete_chat_conversation(
    conversation_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[NeonDatabase, Depends(get_db)],
):
    """Delete a conversation and its messages."""
    ensure_google_user(current_user)
    deleted = await db.delete_conversation(current_user.id, conversation_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or unauthorized.",
        )
    return {"success": True, "id": str(conversation_id)}


@router.post("/feedback", response_model=MessageFeedbackResponseWire)
async def submit_message_feedback(
    payload: MessageFeedbackRequestWire,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[NeonDatabase, Depends(get_db)],
):
    """Record user thumbs-up/down feedback to feed the offline evaluation flywheel."""
    if not settings.FEEDBACK_CAPTURE_ENABLED:
        return MessageFeedbackResponseWire(success=True, recorded=False)

    injected, _ = detect_prompt_injection(payload.query)
    if injected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Feedback payload rejected by security guardrails.",
        )

    if not db or not db.pool:
        return MessageFeedbackResponseWire(success=True, recorded=False)

    safe_response = scrub_sensitive_information(payload.response)
    try:
        async with db.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO message_feedback (
                    user_id, session_id, conversation_id, query, response, rating, reason
                ) VALUES ($1, $2, $3, $4, $5, $6, $7)
                RETURNING id
                """,
                current_user.id,
                payload.sessionId,
                payload.conversationId,
                payload.query,
                safe_response,
                payload.rating,
                payload.reason,
            )
        feedback_id = str(row["id"]) if row else None
        return MessageFeedbackResponseWire(success=True, recorded=True, id=feedback_id)
    except asyncpg.UndefinedTableError:
        return MessageFeedbackResponseWire(success=True, recorded=False)
