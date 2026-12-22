import logging
from threading import Lock
from typing import Any

from sentence_transformers import SentenceTransformer

from app.config import get_settings

logger = logging.getLogger(__name__)

_model_lock = Lock()
_model_instance: SentenceTransformer | None = None


def get_embedding_model() -> SentenceTransformer:
    """Lazily load and cache the SentenceTransformer model (thread-safe singleton)."""
    global _model_instance
    if _model_instance is None:
        with _model_lock:
            if _model_instance is None:
                model_name = get_settings().embedding_model_name
                logger.info("Loading embedding model '%s'", model_name)
                _model_instance = SentenceTransformer(model_name)
                logger.info("Embedding model '%s' loaded", model_name)
    return _model_instance


def get_embedding_tokenizer() -> Any:
    """Return the exact HuggingFace tokenizer used by the embedding model."""
    return get_embedding_model().tokenizer


def embed_texts(texts: list[str], batch_size: int | None = None) -> list[list[float]]:
    """
    Embed a list of strings in batches using normalized vectors.

    Normalization ensures cosine similarity matches dot product consistently
    across stored document chunks and query embeddings.
    """
    if not texts:
        return []

    model = get_embedding_model()
    effective_batch_size = batch_size or get_settings().embedding_batch_size
    vectors = model.encode(
        texts,
        batch_size=effective_batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return vectors.tolist()


def embed_query(query: str) -> list[float]:
    """Embed a single user question using the exact same model and normalization."""
    return embed_texts([query], batch_size=1)[0]
