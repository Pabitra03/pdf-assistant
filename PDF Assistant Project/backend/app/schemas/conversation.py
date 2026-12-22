from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.message import MessageRole
from app.schemas.chat import SourceCitationResponse


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: MessageRole
    content: str
    created_at: datetime
    sources: list[SourceCitationResponse]


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    title: str | None
    created_at: datetime
    updated_at: datetime
    messages: list[MessageResponse]
