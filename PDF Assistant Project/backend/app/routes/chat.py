import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.chat import ChatRequest, ChatResponse
from app.schemas.conversation import ConversationResponse
from app.services.llm_client import (
    LLMClient,
    LLMConfigurationError,
    LLMProviderError,
    get_llm_client,
)
from app.services.qa import answer_question

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


def get_llm_dependency() -> LLMClient:
    """FastAPI dependency returning the configured LLMClient (easy to override in tests)."""
    try:
        return get_llm_client()
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    llm_client: LLMClient = Depends(get_llm_dependency),
) -> ChatResponse:
    """Ask a question against a processed document and receive a grounded, cited answer."""
    try:
        return answer_question(
            db=db,
            document_id=payload.document_id,
            question=payload.question,
            llm_client=llm_client,
            conversation_id=payload.conversation_id,
        )
    except LLMProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.get("/conversations/{conversation_id}", response_model=ConversationResponse)
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> Conversation:
    """Fetch a conversation with all messages and their validated source citations."""
    stmt = (
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .options(selectinload(Conversation.messages).selectinload(Message.sources))
    )
    conversation = db.scalars(stmt).first()
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    return conversation
