from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    document_id: str = Field(..., min_length=1, max_length=36)
    question: str = Field(..., min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=36)

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question must not be empty.")
        return cleaned


class SourceCitationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    citation_number: int
    document_id: str
    file_name: str
    page_number: int
    chunk_index: int
    snippet: str
    score: float | None = None


class ChatResponse(BaseModel):
    conversation_id: str
    user_message_id: str
    assistant_message_id: str
    answer: str
    sources: list[SourceCitationResponse]
