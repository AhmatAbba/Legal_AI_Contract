"""The document processing pipeline: raw upload to structured clauses.

::

    bytes + filename
        -> validate (format, size, magic bytes)
        -> read (PDF / DOCX / TXT)
        -> detect running headers and footers
        -> clean each page
        -> join pages into one text, remembering where each page starts
        -> segment into clauses
        -> map character offsets back to page numbers
        -> ExtractedDocument

Joining the pages *before* segmenting is what fixes the Phase 1 limitation
that a clause split by a page break became two unrelated fragments. Because
every page's position in the joined text is recorded, a clause can still cite
"pages 3-4" precisely.
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from legalguard.documents.cleaning import (
    clean_page_text,
    detect_repeated_lines,
    normalise_whitespace,
)
from legalguard.documents.models import ExtractedClause, ExtractedDocument, PageText
from legalguard.documents.readers import (
    DocumentExtractionError,
    page_has_text_layer,
    read_document,
)
from legalguard.documents.segmentation import segment_document, split_sentences
from legalguard.documents.validation import DocumentValidationError, validate_upload

#: Pages are joined with a single newline, not a blank line, so that a clause
#: continuing across a page break is not split by a false paragraph boundary.
PAGE_JOINER = "\n"

#: Redaction markers seen in public filings: "[*]", "[***]", "[ * ]".
_REDACTION = re.compile(r"\[\s*\*+\s*\]")


def _build_pages(cleaned_pages: List[str], image_counts: List[int]) -> Tuple[str, List[PageText]]:
    """Join cleaned pages into one text and record each page's offsets.

    Args:
        cleaned_pages: Cleaned text of each page, in order.
        image_counts: Images found on each page.

    Returns:
        A ``(full_text, pages)`` tuple.
    """
    pages: List[PageText] = []
    parts: List[str] = []
    offset = 0

    for index, text in enumerate(cleaned_pages):
        start = offset
        end = start + len(text)
        images = image_counts[index] if index < len(image_counts) else 0

        pages.append(
            PageText(
                number=index + 1,
                text=text,
                char_start=start,
                char_end=end,
                has_text_layer=page_has_text_layer(text),
                image_count=images,
            )
        )
        parts.append(text)
        # Every page except the last is followed by the joiner.
        offset = end + (len(PAGE_JOINER) if index < len(cleaned_pages) - 1 else 0)

    return PAGE_JOINER.join(parts), pages


def _page_for_offset(pages: List[PageText], offset: int) -> Optional[int]:
    """Return the 1-based page number containing ``offset``.

    Args:
        pages: Page records with offsets.
        offset: A character position in the joined text.

    Returns:
        The page number, or ``None`` when it cannot be determined.
    """
    for page in pages:
        if page.char_start <= offset < page.char_end:
            return page.number

    # The offset landed on a page joiner, which sits between two pages. It
    # belongs to the end of the PRECEDING page: attributing it to the next one
    # would report a single-page clause as spanning two pages.
    previous: Optional[int] = None
    for page in pages:
        if page.char_start > offset:
            return previous if previous is not None else page.number
        previous = page.number
    return previous


def _comparison_key(text: str) -> str:
    """Lower-case, alphanumeric-only key used to compare two short strings."""
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _is_heading_only(normalized_text: str, section_number: Optional[str],
                     section_title: Optional[str]) -> bool:
    """Return ``True`` when a unit contains nothing but its own heading.

    A heading on its own line, followed by a blank line, is segmented as its
    own unit. It states no obligation, and its number and title are already
    attached to the clause that follows, so reporting it as a clause would be
    noise in the findings table.
    """
    heading = " ".join(p for p in (section_number, section_title) if p)
    if not heading:
        return False
    return _comparison_key(normalized_text) == _comparison_key(heading)


def _clause_warnings(text: str, page_start: Optional[int], page_end: Optional[int]) -> Tuple[str, ...]:
    """Build the warnings attached to a single clause."""
    warnings: List[str] = []

    if page_start is not None and page_end is not None and page_end > page_start:
        warnings.append(
            f"Continues across a page break (pages {page_start}-{page_end}); "
            "check that no text was lost."
        )

    if _REDACTION.search(text):
        warnings.append(
            "Contains redacted text such as [*]. Monetary caps or other terms "
            "may be hidden, so rules that look for amounts may be unreliable."
        )

    return tuple(warnings)


def process_document(data: bytes, filename: str) -> ExtractedDocument:
    """Validate, read, clean and segment one uploaded contract.

    Args:
        data: Raw file bytes.
        filename: Original file name. Used only for its extension and for
            display - never to build a filesystem path.

    Returns:
        A fully populated :class:`~legalguard.documents.models.ExtractedDocument`.

    Raises:
        DocumentValidationError: The file was rejected before parsing
            (unsupported format, empty, too large, contents do not match the
            extension).
        DocumentExtractionError: The file passed validation but could not be
            parsed (corrupted, password protected).

    Note:
        Nothing is written to disk and nothing is sent over the network. The
        document exists only in memory for the duration of the call.
    """
    file_format, validation_warnings = validate_upload(data, filename)
    raw = read_document(data, file_format)

    warnings: List[str] = list(validation_warnings) + list(raw.warnings)

    # --- Clean, removing running headers and footers ----------------------
    repeated = detect_repeated_lines(raw.page_texts)
    if repeated:
        warnings.append(
            f"Removed {len(repeated)} repeated header/footer line(s) found on "
            "most pages."
        )
    cleaned_pages = [clean_page_text(text, repeated) for text in raw.page_texts]

    full_text, pages = _build_pages(cleaned_pages, raw.image_counts)
    has_text_layer = bool(full_text.strip())

    # --- Warn about pages with no text layer ------------------------------
    if file_format == "pdf":
        blank = [page for page in pages if not page.has_text_layer]
        scanned = [page for page in blank if page.image_count > 0]

        if scanned:
            numbers = ", ".join(str(p.number) for p in scanned[:10])
            warnings.append(
                f"Page(s) {numbers} appear to be scanned images with no text "
                "layer. Their text could NOT be read. OCR is not implemented, "
                "so any clause on those pages is missing from this analysis."
            )
        truly_blank = [p for p in blank if p.image_count == 0]
        if truly_blank:
            numbers = ", ".join(str(p.number) for p in truly_blank[:10])
            warnings.append(f"Page(s) {numbers} contain no extractable text.")

    if not has_text_layer:
        warnings.append(
            "No readable text could be extracted from this document. "
            "No clause or risk conclusion can be drawn from it."
        )
        return ExtractedDocument(
            document_name=filename,
            file_format=file_format,
            page_count=raw.page_count,
            pages=pages,
            full_text=full_text,
            clauses=[],
            warnings=warnings,
            has_text_layer=False,
        )

    # --- Segment -----------------------------------------------------------
    raw_clauses = segment_document(full_text, frozenset(raw.heading_lines))
    has_pages = raw.page_count is not None

    clauses: List[ExtractedClause] = []
    index = 0
    for raw_clause in raw_clauses:
        raw_slice = full_text[raw_clause.char_start:raw_clause.char_end]
        original_text = raw_slice.strip()
        normalized_text = normalise_whitespace(original_text)
        if not normalized_text:
            continue

        # A unit that repeats only its own heading carries no obligation.
        if _is_heading_only(
            normalized_text, raw_clause.section_number, raw_clause.section_title
        ):
            continue

        index += 1

        # Offsets of the *stripped* text, so character_start/character_end
        # point exactly at original_text and the page lookup never lands on
        # trailing whitespace belonging to the next page.
        lead = len(raw_slice) - len(raw_slice.lstrip())
        trail = len(raw_slice) - len(raw_slice.rstrip())
        start_offset = raw_clause.char_start + lead
        end_offset = raw_clause.char_end - trail

        # Page numbers only where the format actually has pages.
        page_start = _page_for_offset(pages, start_offset) if has_pages else None
        page_end = _page_for_offset(pages, max(end_offset - 1, 0)) if has_pages else None

        clauses.append(
            ExtractedClause(
                clause_id=f"C{index:04d}",
                section_number=raw_clause.section_number,
                section_title=raw_clause.section_title,
                original_text=original_text,
                normalized_text=normalized_text,
                page_start=page_start,
                page_end=page_end,
                document_name=filename,
                character_start=start_offset,
                character_end=end_offset,
                extraction_warnings=_clause_warnings(normalized_text, page_start, page_end),
                parent_section=raw_clause.parent_section,
                sub_segments=tuple(split_sentences(normalized_text)),
            )
        )

    if not clauses:
        warnings.append(
            "Text was extracted but no clause-sized units were found. The "
            "document may be too short or unusually formatted."
        )

    return ExtractedDocument(
        document_name=filename,
        file_format=file_format,
        page_count=raw.page_count,
        pages=pages,
        full_text=full_text,
        clauses=clauses,
        warnings=warnings,
        has_text_layer=True,
    )


__all__ = [
    "process_document",
    "DocumentValidationError",
    "DocumentExtractionError",
]
