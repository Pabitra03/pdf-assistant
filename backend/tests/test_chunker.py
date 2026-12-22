import pytest

from app.services.chunker import chunk_pages
from app.services.pdf_parser import PageText


def test_chunk_pages_respects_token_limit_and_overlap(fake_tokenizer) -> None:
    words = [f"word{i}" for i in range(450)]
    pages = [PageText(page_number=1, text=" ".join(words))]

    chunks = chunk_pages(
        pages=pages,
        tokenizer=fake_tokenizer,
        chunk_size_tokens=200,
        chunk_overlap_tokens=40,
    )

    assert len(chunks) >= 3
    assert all(chunk.token_count <= 200 for chunk in chunks)
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.page_number == 1 for chunk in chunks)

    # Adjacent chunks on the same page should share overlapping boundary tokens.
    first_words = set(chunks[0].text.split())
    second_words = set(chunks[1].text.split())
    overlap = first_words.intersection(second_words)
    assert len(overlap) >= 20


def test_chunk_pages_preserves_page_numbers_across_pages(fake_tokenizer) -> None:
    pages = [
        PageText(page_number=1, text=" ".join(f"p1w{i}" for i in range(260))),
        PageText(page_number=3, text=" ".join(f"p3w{i}" for i in range(50))),
    ]

    chunks = chunk_pages(
        pages=pages,
        tokenizer=fake_tokenizer,
        chunk_size_tokens=200,
        chunk_overlap_tokens=40,
    )

    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert chunks[0].page_number == 1
    assert chunks[-1].page_number == 3


def test_chunk_pages_rejects_invalid_parameters(fake_tokenizer) -> None:
    pages = [PageText(page_number=1, text="hello world")]

    with pytest.raises(ValueError):
        chunk_pages(pages, fake_tokenizer, chunk_size_tokens=0, chunk_overlap_tokens=0)

    with pytest.raises(ValueError):
        chunk_pages(pages, fake_tokenizer, chunk_size_tokens=100, chunk_overlap_tokens=100)
