import logging
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any

import chromadb
from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection

from app.config import get_settings
from app.services.chunker import TextChunk

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VectorMatch:
    text: str
    document_id: str
    page_number: int
    chunk_index: int
    score: float  # Cosine similarity in [-1, 1]; higher is more relevant


class VectorStore:
    """Thin persistent wrapper around a single ChromaDB collection."""

    def __init__(self, persist_dir: Path, collection_name: str) -> None:
        persist_dir.mkdir(parents=True, exist_ok=True)
        self._client: ClientAPI = chromadb.PersistentClient(path=str(persist_dir))
        self._collection: Collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            "Initialized ChromaDB collection '%s' at %s",
            collection_name,
            persist_dir,
        )

    def upsert_chunks(
        self,
        document_id: str,
        chunks: list[TextChunk],
        embeddings: list[list[float]],
    ) -> None:
        """Persist document chunks with deterministic IDs and citation metadata."""
        if len(chunks) != len(embeddings):
            raise ValueError("Number of chunks must match number of embeddings.")
        if not chunks:
            return

        ids = [f"{document_id}:{chunk.chunk_index}" for chunk in chunks]
        documents = [chunk.text for chunk in chunks]
        metadatas: list[dict[str, Any]] = [
            {
                "document_id": document_id,
                "page": chunk.page_number,
                "chunk_index": chunk.chunk_index,
            }
            for chunk in chunks
        ]

        self._collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        logger.info("Upserted %d chunks into ChromaDB for document %s", len(chunks), document_id)

    def query_chunks(
        self,
        document_id: str,
        query_embedding: list[float],
        top_k: int = 5,
    ) -> list[VectorMatch]:
        """Return the top-k most similar chunks belonging to document_id."""
        available = self.count_document_chunks(document_id)
        if available == 0:
            return []

        n_results = min(top_k, available)
        result = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where={"document_id": document_id},
            include=["documents", "metadatas", "distances"],
        )

        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]

        matches: list[VectorMatch] = []
        for text, meta, distance in zip(documents, metadatas, distances):
            # ChromaDB cosine distance is (1 - cosine_similarity).
            similarity = round(1.0 - float(distance), 4)
            matches.append(
                VectorMatch(
                    text=text,
                    document_id=str(meta["document_id"]),
                    page_number=int(meta["page"]),
                    chunk_index=int(meta["chunk_index"]),
                    score=similarity,
                )
            )

        matches.sort(key=lambda m: m.score, reverse=True)
        return matches

    def delete_document_chunks(self, document_id: str) -> None:
        """Remove all stored vectors belonging to a document."""
        self._collection.delete(where={"document_id": document_id})
        logger.info("Deleted ChromaDB chunks for document %s", document_id)

    def count_document_chunks(self, document_id: str) -> int:
        """Return the number of vectors currently stored for a document."""
        result = self._collection.get(where={"document_id": document_id}, include=[])
        return len(result["ids"])


_store_lock = Lock()
_store_instance: VectorStore | None = None


def get_vector_store() -> VectorStore:
    """Return the singleton persistent VectorStore instance."""
    global _store_instance
    if _store_instance is None:
        with _store_lock:
            if _store_instance is None:
                settings = get_settings()
                _store_instance = VectorStore(
                    persist_dir=settings.chroma_dir_path,
                    collection_name=settings.chroma_collection_name,
                )
    return _store_instance
