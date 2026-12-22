import logging

from app.config import get_settings
from app.database import SessionLocal
from app.models.document import Document, DocumentStatus
from app.services.chunker import chunk_pages
from app.services.embeddings import embed_texts, get_embedding_tokenizer
from app.services.pdf_parser import NoExtractableTextError, PDFParseError, extract_pages
from app.services.storage import get_stored_file_path
from app.services.vector_store import get_vector_store

logger = logging.getLogger(__name__)


def ingest_document(document_id: str) -> None:
    """
    Background ingestion pipeline for an uploaded PDF:
    extract text per page -> chunk by tokens -> embed in batches -> upsert to ChromaDB.

    Opens its own SQLAlchemy session because the request session is already closed
    when FastAPI runs BackgroundTasks.
    """
    settings = get_settings()
    db = SessionLocal()
    try:
        document = db.get(Document, document_id)
        if document is None:
            logger.warning("Skipping ingestion: document %s no longer exists", document_id)
            return

        logger.info("Starting ingestion for document %s (%s)", document_id, document.original_filename)
        pdf_path = get_stored_file_path(document.stored_filename)

        page_count, pages = extract_pages(pdf_path)
        document.page_count = page_count

        tokenizer = get_embedding_tokenizer()
        chunks = chunk_pages(
            pages=pages,
            tokenizer=tokenizer,
            chunk_size_tokens=settings.chunk_size_tokens,
            chunk_overlap_tokens=settings.chunk_overlap_tokens,
        )
        if not chunks:
            raise NoExtractableTextError(
                "No text chunks could be created from this PDF."
            )

        texts = [chunk.text for chunk in chunks]
        embeddings = embed_texts(texts, batch_size=settings.embedding_batch_size)
        get_vector_store().upsert_chunks(document_id, chunks, embeddings)

        document.status = DocumentStatus.READY
        document.error_message = None
        db.commit()
        logger.info(
            "Finished ingestion for document %s: %d pages, %d chunks",
            document_id,
            page_count,
            len(chunks),
        )
    except (NoExtractableTextError, PDFParseError) as exc:
        logger.warning("Ingestion failed for document %s: %s", document_id, exc)
        db.rollback()
        document = db.get(Document, document_id)
        if document is not None:
            document.status = DocumentStatus.FAILED
            document.error_message = str(exc)
            db.commit()
    except Exception:
        logger.exception("Unexpected error during ingestion for document %s", document_id)
        db.rollback()
        try:
            get_vector_store().delete_document_chunks(document_id)
        except Exception:
            logger.exception("Failed to roll back ChromaDB chunks for document %s", document_id)

        document = db.get(Document, document_id)
        if document is not None:
            document.status = DocumentStatus.FAILED
            document.error_message = "Unexpected error while processing this document."
            db.commit()
    finally:
        db.close()
