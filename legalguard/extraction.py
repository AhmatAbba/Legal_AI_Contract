"""Document reading and clause segmentation.

Two responsibilities:

1. :func:`extract_pages` turns raw file bytes into ``(page_number, text)`` pairs.
   Page numbers are kept so that every finding can cite its source page.
2. :func:`split_clauses` cuts a page of text into individual clause-sized chunks.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator, List, Tuple

import pymupdf

from legalguard.config import MAX_CLAUSE_WORDS, MIN_CLAUSE_WORDS

#: One extracted page: its 1-based number and its plain text.
Page = Tuple[int, str]

# A clause boundary is either a blank line, or a newline followed by a numbered
# heading such as "3." or "12)". Real contracts use far more complex layouts,
# so this is a deliberately simple baseline.
_CLAUSE_BOUNDARY = re.compile(r"\n\s*\n|\n(?=\s*\d{1,3}[.)]\s+)")

# Sentence boundary: punctuation followed by whitespace.
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")


def extract_pages(data: bytes, filename: str) -> List[Page]:
    """Extract the text of every page of a contract.

    Args:
        data: Raw file content as bytes.
        filename: Original file name; only its extension is inspected to decide
            how to read ``data``.

    Returns:
        A list of ``(page_number, text)`` tuples, numbered from 1. A plain text
        file is treated as a single page.

    Raises:
        ValueError: If the PDF is password protected.
        UnicodeDecodeError: If a ``.txt`` file is not valid UTF-8.

    Note:
        Scanned/image-only PDFs yield empty text because OCR is not implemented.
        The caller is expected to warn the user about empty pages.
    """
    if Path(filename).suffix.lower() == ".txt":
        # "utf-8-sig" transparently strips the byte-order mark Windows editors add.
        return [(1, data.decode("utf-8-sig"))]

    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("Password-protected PDFs are not supported.")
        # sort=True reads text in natural reading order rather than draw order.
        return [(i + 1, page.get_text(sort=True)) for i, page in enumerate(doc)]


def split_clauses(text: str) -> Iterator[str]:
    """Split one page of contract text into clause-sized chunks.

    Blank lines and numbered headings are used as simple clause boundaries.
    Very short chunks are discarded as noise (headers, page numbers), and very
    long chunks are split again into sentences so that an entire unstructured
    page is not reported as one giant clause.

    Args:
        text: Plain text of a single page.

    Yields:
        Whitespace-normalised clause strings of at least
        :data:`~legalguard.config.MIN_CLAUSE_WORDS` words.
    """
    for chunk in _CLAUSE_BOUNDARY.split(text):
        # Collapse line breaks and repeated spaces into single spaces.
        chunk = " ".join(chunk.split())
        if len(chunk.split()) < MIN_CLAUSE_WORDS:
            continue

        if len(chunk.split()) > MAX_CLAUSE_WORDS:
            for sentence in _SENTENCE_BOUNDARY.split(chunk):
                if len(sentence.split()) >= MIN_CLAUSE_WORDS:
                    yield sentence
        else:
            yield chunk
