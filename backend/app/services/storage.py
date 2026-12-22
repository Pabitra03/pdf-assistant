import logging
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile, status

from app.config import get_settings

logger = logging.getLogger(__name__)

ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",
}
PDF_MAGIC_PREFIX = b"%PDF-"
READ_CHUNK_SIZE = 1024 * 1024  # 1 MiB


class FileValidationError(Exception):
    """Raised when an uploaded file fails type, signature, or size validation."""

    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _sanitize_original_filename(filename: str | None) -> str:
    if not filename:
        raise FileValidationError("Uploaded file must have a filename.")
    # Strip any directory components supplied by the client.
    cleaned = Path(filename).name.strip()
    if not cleaned:
        raise FileValidationError("Uploaded file must have a valid filename.")
    if not cleaned.lower().endswith(".pdf"):
        raise FileValidationError("Only PDF files (.pdf) are supported.")
    return cleaned[:255]


async def save_uploaded_pdf(upload_file: UploadFile) -> tuple[str, str, str, int]:
    """
    Validate and stream an uploaded PDF to disk under a generated UUID filename.

    Returns:
        (original_filename, stored_filename, normalized_content_type, file_size_bytes)
    """
    settings = get_settings()
    original_filename = _sanitize_original_filename(upload_file.filename)
    content_type = (upload_file.content_type or "application/pdf").lower().strip()

    if content_type not in ALLOWED_CONTENT_TYPES:
        raise FileValidationError(
            f"Unsupported content type '{content_type}'. Only PDF files are allowed."
        )

    settings.upload_dir_path.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid4()}.pdf"
    destination = settings.upload_dir_path / stored_filename

    total_bytes = 0
    first_chunk_checked = False

    try:
        with destination.open("wb") as out_file:
            while True:
                chunk = await upload_file.read(READ_CHUNK_SIZE)
                if not chunk:
                    break

                if not first_chunk_checked:
                    if not chunk.startswith(PDF_MAGIC_PREFIX):
                        raise FileValidationError(
                            "Uploaded file is not a valid PDF (missing PDF header)."
                        )
                    first_chunk_checked = True

                total_bytes += len(chunk)
                if total_bytes > settings.max_upload_size_bytes:
                    raise FileValidationError(
                        f"File exceeds the maximum allowed size of {settings.max_upload_size_mb} MB.",
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    )

                out_file.write(chunk)
    except FileValidationError:
        destination.unlink(missing_ok=True)
        raise
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await upload_file.close()

    if total_bytes == 0:
        destination.unlink(missing_ok=True)
        raise FileValidationError("Uploaded file is empty.")

    logger.info(
        "Saved uploaded PDF '%s' as '%s' (%d bytes)",
        original_filename,
        stored_filename,
        total_bytes,
    )
    return original_filename, stored_filename, "application/pdf", total_bytes


def get_stored_file_path(stored_filename: str) -> Path:
    """Resolve a stored PDF path safely inside the configured upload directory."""
    upload_root = get_settings().upload_dir_path.resolve()
    target = (upload_root / Path(stored_filename).name).resolve()
    if upload_root not in target.parents:
        raise ValueError("Resolved file path escapes upload directory.")
    return target


def delete_stored_file(stored_filename: str) -> bool:
    """Delete a stored PDF from disk if it exists. Returns True if removed."""
    path = get_stored_file_path(stored_filename)
    if path.exists():
        path.unlink()
        logger.info("Deleted stored PDF file '%s'", stored_filename)
        return True
    logger.warning("Stored PDF file '%s' was already missing on disk", stored_filename)
    return False
