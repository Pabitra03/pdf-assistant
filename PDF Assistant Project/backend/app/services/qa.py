import logging
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.document import Document, DocumentStatus
from app.models.message import Message, MessageRole
from app.models.message_source import MessageSource
from app.schemas.chat import ChatResponse, SourceCitationResponse
from app.services.citations import (
    NOT_FOUND_MESSAGE,
    SYSTEM_PROMPT,
    build_user_prompt,
    extract_and_validate_citations,
)
from app.services.llm_client import LLMClient
from app.services.retrieval import retrieve_top_chunks

logger = logging.getLogger(__name__)


def answer_question(
    db: Session,
    document_id: str,
    question: str,
    llm_client: LLMClient,
    conversation_id: str | None = None,
) -> ChatResponse:
    """
    Execute the full RAG question-answering flow and persist messages/citations atomically.

    Persisting the user message, assistant message, and validated citations in a single
    transaction ensures a failed LLM call never leaves dangling unanswered messages.
    """
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    if document.status == DocumentStatus.PROCESSING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document is still being processed. Please wait until it is ready.",
        )
    if document.status == DocumentStatus.FAILED:
        reason = document.error_message or "Ingestion failed."
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot query a failed document: {reason}",
        )

    conversation: Conversation | None = None
    if conversation_id is not None:
        conversation = db.get(Conversation, conversation_id)
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
        if conversation.document_id != document.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Conversation does not belong to the specified document.",
            )

    chunks = retrieve_top_chunks(
        document_id=document.id,
        file_name=document.original_filename,
        query=question,
    )

    if not chunks:
        cleaned_answer = NOT_FOUND_MESSAGE
        validated_citations = []
    else:
        user_prompt = build_user_prompt(question=question, chunks=chunks)
        raw_answer = llm_client.generate(system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt)
        cleaned_answer, validated_citations = extract_and_validate_citations(raw_answer, chunks)

    now = datetime.now(timezone.utc)
    if conversation is None:
        conversation = Conversation(
            document_id=document.id,
            title=question[:100],
            created_at=now,
            updated_at=now,
        )
        db.add(conversation)
        db.flush()
    else:
        conversation.updated_at = now

    user_message = Message(
        conversation_id=conversation.id,
        role=MessageRole.USER,
        content=question,
        created_at=now,
    )
    assistant_message = Message(
        conversation_id=conversation.id,
        role=MessageRole.ASSISTANT,
        content=cleaned_answer,
        created_at=datetime.now(timezone.utc),
    )
    db.add_all([user_message, assistant_message])
    db.flush()

    source_rows = [
        MessageSource(
            message_id=assistant_message.id,
            document_id=citation.document_id,
            citation_number=citation.citation_number,
            file_name=citation.file_name,
            page_number=citation.page_number,
            chunk_index=citation.chunk_index,
            snippet=citation.snippet,
            score=citation.score,
        )
        for citation in validated_citations
    ]
    db.add_all(source_rows)
    db.commit()

    logger.info(
        "Answered question in conversation %s for document %s (%d valid citations)",
        conversation.id,
        document.id,
        len(validated_citations),
    )

    return ChatResponse(
        conversation_id=conversation.id,
        user_message_id=user_message.id,
        assistant_message_id=assistant_message.id,
        answer=cleaned_answer,
        sources=[
            SourceCitationResponse(
                citation_number=c.citation_number,
                document_id=c.document_id,
                file_name=c.file_name,
                page_number=c.page_number,
                chunk_index=c.chunk_index,
                snippet=c.snippet,
                score=c.score,
            )
            for c in validated_citations
        ],
    )
