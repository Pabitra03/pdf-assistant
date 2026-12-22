import pytest

from app.services.chunker import TextChunk
from app.services.retrieval import retrieve_top_chunks


def test_retrieve_top_chunks_filters_by_document_and_sorts_by_score(temp_vector_store) -> None:
    doc_a_chunks = [
        TextChunk(text=f"Doc A chunk {i}", page_number=i + 1, chunk_index=i, token_count=4)
        for i in range(6)
    ]
    doc_a_embeddings = [
        [1.0, 0.0, 0.0],  # exact match
        [0.9, 0.4359, 0.0],
        [0.8, 0.6, 0.0],
        [0.7, 0.7141, 0.0],
        [0.6, 0.8, 0.0],
        [0.0, 1.0, 0.0],  # lowest similarity (should be cut off at top_k=5)
    ]
    temp_vector_store.upsert_chunks("doc-a", doc_a_chunks, doc_a_embeddings)

    # Another document with an identical vector to the query must NEVER leak into doc-a results.
    doc_b_chunks = [
        TextChunk(text="Secret doc B content", page_number=1, chunk_index=0, token_count=4)
    ]
    temp_vector_store.upsert_chunks("doc-b", doc_b_chunks, [[1.0, 0.0, 0.0]])

    results = retrieve_top_chunks(
        document_id="doc-a",
        file_name="alpha.pdf",
        query="test question",
        top_k=5,
        embed_fn=lambda _q: [1.0, 0.0, 0.0],
        vector_store=temp_vector_store,
    )

    assert len(results) == 5
    assert all(chunk.document_id == "doc-a" for chunk in results)
    assert all(chunk.file_name == "alpha.pdf" for chunk in results)
    assert results[0].text == "Doc A chunk 0"
    assert results[0].page_number == 1
    assert all(
        results[i].score >= results[i + 1].score for i in range(len(results) - 1)
    )


def test_retrieve_top_chunks_returns_empty_for_missing_document(temp_vector_store) -> None:
    results = retrieve_top_chunks(
        document_id="nonexistent",
        file_name="missing.pdf",
        query="anything",
        embed_fn=lambda _q: [1.0, 0.0, 0.0],
        vector_store=temp_vector_store,
    )
    assert results == []


def test_retrieve_top_chunks_rejects_empty_query(temp_vector_store) -> None:
    with pytest.raises(ValueError):
        retrieve_top_chunks(
            document_id="doc-a",
            file_name="alpha.pdf",
            query="   ",
            embed_fn=lambda _q: [1.0, 0.0, 0.0],
            vector_store=temp_vector_store,
        )
