from dataclasses import dataclass
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.services.pdf_parser import PageText


@dataclass(frozen=True)
class TextChunk:
    text: str
    page_number: int
    chunk_index: int  # 0-indexed sequentially across the whole document
    token_count: int


def _count_tokens(tokenizer: Any, text: str) -> int:
    return len(tokenizer.encode(text, add_special_tokens=False))


def chunk_pages(
    pages: list[PageText],
    tokenizer: Any,
    chunk_size_tokens: int = 200,
    chunk_overlap_tokens: int = 40,
) -> list[TextChunk]:
    """
    Split extracted pages into token-bounded chunks using the embedding model's tokenizer.

    Splitting page-by-page ensures every chunk maps cleanly to a single exact page number
    for citations, while chunk_index increments sequentially across the entire document.
    """
    if chunk_size_tokens <= 0:
        raise ValueError("chunk_size_tokens must be positive.")
    if chunk_overlap_tokens < 0 or chunk_overlap_tokens >= chunk_size_tokens:
        raise ValueError("chunk_overlap_tokens must be >= 0 and < chunk_size_tokens.")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size_tokens,
        chunk_overlap=chunk_overlap_tokens,
        length_function=lambda text: _count_tokens(tokenizer, text),
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: list[TextChunk] = []
    chunk_index = 0

    for page in pages:
        page_texts = splitter.split_text(page.text)
        for text in page_texts:
            cleaned = text.strip()
            if not cleaned:
                continue
            chunks.append(
                TextChunk(
                    text=cleaned,
                    page_number=page.page_number,
                    chunk_index=chunk_index,
                    token_count=_count_tokens(tokenizer, cleaned),
                )
            )
            chunk_index += 1

    return chunks
