import logging
from collections.abc import Callable
from dataclasses import dataclass

from app.config import get_settings
from app.services.embeddings import embed_query
from app.services.vector_store import VectorStore, get_vector_store

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetrievedChunk:
    document_id: str
    file_name: str
    page_number: int
    chunk_index: int
    text: str
    score: float


def retrieve_top_chunks(
    document_id: str,
    file_name: str,
    query: str,
    top_k: int | None = None,
    embed_fn: Callable[[str], list[float]] | None = None,
    vector_store: VectorStore | None = None,
) -> list[RetrievedChunk]:
    """
    Embed a user question with the ingestion embedding model and retrieve the top-k
    matching chunks filtered strictly to the target document.
    """
    cleaned_query = query.strip()
    if not cleaned_query:
        raise ValueError("Query must not be empty.")

    effective_top_k = top_k if top_k is not None else get_settings().retrieval_top_k
    if effective_top_k <= 0:
        raise ValueError("top_k must be positive.")

    embedding_func = embed_fn or embed_query
    store = vector_store or get_vector_store()

    query_embedding = embedding_func(cleaned_query)
    matches = store.query_chunks(
        document_id=document_id,
        query_embedding=query_embedding,
        top_k=effective_top_k,
    )

    chunks = [
        RetrievedChunk(
            document_id=match.document_id,
            file_name=file_name,
            page_number=match.page_number,
            chunk_index=match.chunk_index,
            text=match.text,
            score=match.score,
        )
        for match in matches
    ]
    logger.info(
        "Retrieved %d chunks for document %s (top_k=%d)",
        len(chunks),
        document_id,
        effective_top_k,
    )
    return chunks
