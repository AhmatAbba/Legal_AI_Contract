"""Simple document reading and clause segmentation (Phase 1 API).

.. note::
   **Superseded by** :mod:`legalguard.documents`. The Phase 3 pipeline
   (:func:`legalguard.documents.process_document`) adds upload validation,
   heading detection, section numbers, character offsets, running
   header/footer removal, scanned-page detection, and clauses that survive a
   page break. The Streamlit application uses that pipeline.

   This module is kept because it is a small, readable baseline and because
   :func:`legalguard.auditor.audit` still accepts its ``(page, text)`` output.

Two responsibilities:

1. :func:`extract_pages` turns raw file bytes into ``(page_number, text)`` pairs.
   Page numbers are kept so that every finding can cite its source page.
2. :func:`split_clauses` cuts a page of text into individual clause-sized chunks.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator, List, Tuple

from legalguard.config import MAX_CLAUSE_WORDS, MIN_CLAUSE_WORDS
from legalguard.documents.readers import read_document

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
        A list of ``(page_number, text)`` tuples, numbered from 1. DOCX and
        plain text files are treated as a single page, because neither format
        records real page boundaries.

    Raises:
        ValueError: If the document is password protected or cannot be parsed.
            :class:`~legalguard.documents.readers.DocumentExtractionError` is
            a ``ValueError``, so either form of handler catches it.

    Note:
        Scanned/image-only PDFs yield empty text because OCR is not implemented.
        The caller is expected to warn the user about empty pages;
        :func:`legalguard.documents.process_document` detects this explicitly.
    """
    suffix = Path(filename).suffix.lower().lstrip(".")
    # Anything unrecognised is attempted as a PDF, matching Phase 1 behaviour.
    file_format = suffix if suffix in {"pdf", "docx", "txt"} else "pdf"

    raw = read_document(data, file_format)
    return [(index + 1, text) for index, text in enumerate(raw.page_texts)]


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
