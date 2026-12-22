from app.models.document import Document, DocumentStatus
from app.services.chunker import TextChunk


def test_health_endpoint(client) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_upload_rejects_non_pdf_and_spoofed_pdf(client) -> None:
    bad_ext = client.post(
        "/documents",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert bad_ext.status_code == 400

    spoofed = client.post(
        "/documents",
        files={"file": ("fake.pdf", b"not really a pdf", "application/pdf")},
    )
    assert spoofed.status_code == 400


def test_upload_get_list_and_delete_document(
    client,
    monkeypatch,
    temp_vector_store,
) -> None:
    queued_ids: list[str] = []
    monkeypatch.setattr(
        "app.routes.documents.ingest_document",
        lambda doc_id: queued_ids.append(doc_id),
    )

    upload_resp = client.post(
        "/documents",
        files={"file": ("sample.pdf", b"%PDF-1.4\n%fake-body", "application/pdf")},
    )
    assert upload_resp.status_code == 202
    created = upload_resp.json()
    doc_id = created["id"]
    assert created["original_filename"] == "sample.pdf"
    assert created["status"] == "processing"
    assert "stored_filename" not in created
    assert queued_ids == [doc_id]

    # Seed vectors for this document to verify DELETE cleans ChromaDB too.
    temp_vector_store.upsert_chunks(
        doc_id,
        [TextChunk(text="Sample text", page_number=1, chunk_index=0, token_count=2)],
        [[1.0, 0.0, 0.0]],
    )
    assert temp_vector_store.count_document_chunks(doc_id) == 1

    list_resp = client.get("/documents")
    assert list_resp.status_code == 200
    assert len(list_resp.json()["documents"]) == 1

    get_resp = client.get(f"/documents/{doc_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == doc_id

    delete_resp = client.delete(f"/documents/{doc_id}")
    assert delete_resp.status_code == 200
    assert delete_resp.json() == {"id": doc_id, "deleted": True}
    assert temp_vector_store.count_document_chunks(doc_id) == 0
    assert client.get(f"/documents/{doc_id}").status_code == 404


def test_chat_flow_citations_and_conversation_history(
    client,
    test_db_session,
    temp_vector_store,
    fake_llm,
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        "app.services.retrieval.embed_query",
        lambda _q: [1.0, 0.0, 0.0],
    )

    # Create a ready document directly for focused chat endpoint testing.
    doc = Document(
        original_filename="contract.pdf",
        stored_filename="contract-uuid.pdf",
        content_type="application/pdf",
        file_size_bytes=1234,
        page_count=3,
        status=DocumentStatus.READY,
    )
    test_db_session.add(doc)
    test_db_session.commit()
    test_db_session.refresh(doc)

    temp_vector_store.upsert_chunks(
        doc.id,
        [
            TextChunk(
                text="This contract renews automatically every 12 months.",
                page_number=1,
                chunk_index=0,
                token_count=7,
            ),
            TextChunk(
                text="Either party may cancel with 30 days written notice.",
                page_number=3,
                chunk_index=1,
                token_count=9,
            ),
        ],
        [[1.0, 0.0, 0.0], [0.95, 0.3122, 0.0]],
    )

    # First question starts a new conversation.
    chat_resp = client.post(
        "/chat",
        json={"document_id": doc.id, "question": "How does renewal work?"},
    )
    assert chat_resp.status_code == 200
    body = chat_resp.json()
    convo_id = body["conversation_id"]

    # FakeLLMClient cites [1], [2], and invalid [6] — [6] must be stripped.
    assert "[6]" not in body["answer"]
    assert "[1]" in body["answer"]
    assert "[2]" in body["answer"]
    assert [s["citation_number"] for s in body["sources"]] == [1, 2]
    assert body["sources"][0]["file_name"] == "contract.pdf"
    assert body["sources"][0]["page_number"] == 1
    assert body["sources"][1]["page_number"] == 3
    assert len(fake_llm.calls) == 1

    # Follow-up question appends to the same conversation.
    followup_resp = client.post(
        "/chat",
        json={
            "document_id": doc.id,
            "question": "What about cancellation?",
            "conversation_id": convo_id,
        },
    )
    assert followup_resp.status_code == 200
    assert followup_resp.json()["conversation_id"] == convo_id

    convo_resp = client.get(f"/conversations/{convo_id}")
    assert convo_resp.status_code == 200
    convo = convo_resp.json()
    assert len(convo["messages"]) == 4
    assert [m["role"] for m in convo["messages"]] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert len(convo["messages"][1]["sources"]) == 2

    # Deleting the document cascades to conversations and messages.
    assert client.delete(f"/documents/{doc.id}").status_code == 200
    assert client.get(f"/conversations/{convo_id}").status_code == 404


def test_chat_rejects_unready_and_missing_documents(client, test_db_session) -> None:
    processing_doc = Document(
        original_filename="busy.pdf",
        stored_filename="busy.pdf",
        content_type="application/pdf",
        file_size_bytes=500,
        status=DocumentStatus.PROCESSING,
    )
    failed_doc = Document(
        original_filename="scanned.pdf",
        stored_filename="scanned.pdf",
        content_type="application/pdf",
        file_size_bytes=500,
        status=DocumentStatus.FAILED,
        error_message="No extractable text was found.",
    )
    test_db_session.add_all([processing_doc, failed_doc])
    test_db_session.commit()

    assert (
        client.post("/chat", json={"document_id": "missing", "question": "Hi"}).status_code
        == 404
    )
    assert (
        client.post(
            "/chat", json={"document_id": processing_doc.id, "question": "Hi"}
        ).status_code
        == 409
    )
    failed_resp = client.post(
        "/chat", json={"document_id": failed_doc.id, "question": "Hi"}
    )
    assert failed_resp.status_code == 409
    assert "No extractable text" in failed_resp.json()["detail"]
