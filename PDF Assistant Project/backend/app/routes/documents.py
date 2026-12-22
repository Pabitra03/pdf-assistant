import logging

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.document import Document, DocumentStatus
from app.schemas.document import DocumentDeleteResponse, DocumentListResponse, DocumentResponse
from app.services.ingestion import ingest_document
from app.services.storage import FileValidationError, delete_stored_file, save_uploaded_pdf
from app.services.vector_store import get_vector_store

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> Document:
    """Validate and save a PDF, record it as processing, and queue ingestion."""
    try:
        original_filename, stored_filename, content_type, file_size = await save_uploaded_pdf(file)
    except FileValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    document = Document(
        original_filename=original_filename,
        stored_filename=stored_filename,
        content_type=content_type,
        file_size_bytes=file_size,
        status=DocumentStatus.PROCESSING,
    )

    try:
        db.add(document)
        db.commit()
        db.refresh(document)
    except Exception:
        db.rollback()
        delete_stored_file(stored_filename)
        raise

    background_tasks.add_task(ingest_document, document.id)
    logger.info("Queued background ingestion for document %s", document.id)
    return document


@router.get("", response_model=DocumentListResponse)
def list_documents(db: Session = Depends(get_db)) -> DocumentListResponse:
    """List all uploaded documents ordered newest first."""
    stmt = select(Document).order_by(Document.created_at.desc())
    docs = list(db.scalars(stmt).all())
    return DocumentListResponse(documents=docs)


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(document_id: str, db: Session = Depends(get_db)) -> Document:
    """Return metadata and ingestion status for a single document."""
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return document


@router.delete("/{document_id}", response_model=DocumentDeleteResponse)
def delete_document(document_id: str, db: Session = Depends(get_db)) -> DocumentDeleteResponse:
    """Delete a document's vectors, database rows (cascaded), and stored PDF file."""
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    stored_filename = document.stored_filename

    # Delete vectors first so a ChromaDB failure leaves the DB row intact for retry.
    get_vector_store().delete_document_chunks(document_id)

    db.delete(document)
    db.commit()

    delete_stored_file(stored_filename)
    logger.info("Deleted document %s (vectors, DB rows, and file)", document_id)
    return DocumentDeleteResponse(id=document_id, deleted=True)
