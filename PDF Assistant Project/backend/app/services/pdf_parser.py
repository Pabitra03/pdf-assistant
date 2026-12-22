import logging
import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

logger = logging.getLogger(__name__)

MIN_TOTAL_TEXT_CHARS = 10
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_TRAILING_SPACE_RE = re.compile(r"[ \t]+\n")


class PDFParseError(Exception):
    """Raised when a PDF cannot be read (corrupt or encrypted)."""


class NoExtractableTextError(Exception):
    """Raised when a PDF appears to be scanned/image-only with no extractable text."""


@dataclass(frozen=True)
class PageText:
    page_number: int  # 1-indexed for user citations
    text: str


def _normalize_text(raw: str) -> str:
    text = raw.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = _TRAILING_SPACE_RE.sub("\n", text)
    text = _MULTI_NEWLINE_RE.sub("\n\n", text)
    return text.strip()


def extract_pages(pdf_path: Path) -> tuple[int, list[PageText]]:
    """
    Extract normalized text page-by-page from a PDF.

    Returns:
        (total_page_count, list_of_non_empty_PageText)
    """
    try:
        reader = PdfReader(str(pdf_path))
    except PdfReadError as exc:
        raise PDFParseError(f"Could not read PDF file: {exc}") from exc
    except Exception as exc:
        raise PDFParseError(f"Unexpected error while opening PDF: {exc}") from exc

    if reader.is_encrypted:
        raise PDFParseError(
            "This PDF is password-protected or encrypted. Please upload an unencrypted PDF."
        )

    total_pages = len(reader.pages)
    if total_pages == 0:
        raise PDFParseError("The uploaded PDF contains zero pages.")

    pages: list[PageText] = []
    total_chars = 0

    for idx, page in enumerate(reader.pages, start=1):
        try:
            raw_text = page.extract_text() or ""
        except Exception as exc:
            logger.warning("Failed to extract text from page %d of %s: %s", idx, pdf_path.name, exc)
            raw_text = ""

        cleaned = _normalize_text(raw_text)
        if cleaned:
            pages.append(PageText(page_number=idx, text=cleaned))
            total_chars += len(cleaned)

    if total_chars < MIN_TOTAL_TEXT_CHARS:
        raise NoExtractableTextError(
            "No extractable text was found in this PDF. It appears to be a scanned or "
            "image-only document, and OCR is not currently supported."
        )

    logger.info(
        "Extracted text from %d/%d pages (%d characters) in %s",
        len(pages),
        total_pages,
        total_chars,
        pdf_path.name,
    )
    return total_pages, pages
