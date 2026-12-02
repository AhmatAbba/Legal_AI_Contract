"""Format-specific readers: PDF, DOCX and TXT to raw per-page text.

Each reader returns a :class:`RawDocument`: the text of each page, the page
count where the format has one, and any warnings worth showing the user.

Page numbers
------------
Only PDF has real pages, so only PDF reports a page count. DOCX pagination is
decided by the word processor at render time and is not stored in the file;
TXT has no pages at all. For those formats ``page_count`` is ``None`` and
clause page references read ``"n/a"``. **Page numbers are never invented** - a
fabricated reference would make a finding look verifiable when it is not.

Security
--------
Readers extract text only. Embedded JavaScript, macros, actions and external
references are never executed or followed, and nothing is sent to a network.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import List, Optional

import pymupdf

from legalguard.config import MIN_CHARS_PER_TEXT_PAGE


class DocumentExtractionError(ValueError):
    """Raised when a file passes validation but cannot be parsed.

    The message is safe to display: it describes the failure without quoting
    any document content.

    Subclasses :class:`ValueError` so that code written against the Phase 1
    API, which raised ``ValueError`` for an unreadable PDF, keeps working.
    """


@dataclass
class RawDocument:
    """Unprocessed reader output, before cleaning and segmentation.

    Attributes:
        page_texts: Raw text of each page, in order.
        page_count: Number of pages, or ``None`` for page-less formats.
        image_counts: Images found on each page (PDF only).
        warnings: Problems noticed while reading.
        heading_lines: Lines the format itself declares to be headings. DOCX
            stores this in the paragraph style, which is far more reliable
            than guessing from the text, so it is passed to the segmenter.
    """

    page_texts: List[str]
    page_count: Optional[int]
    image_counts: List[int] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    heading_lines: List[str] = field(default_factory=list)


def read_pdf(data: bytes) -> RawDocument:
    """Read every page of a PDF, preserving real page numbers.

    Args:
        data: Raw PDF bytes.

    Returns:
        A :class:`RawDocument` with one entry per page.

    Raises:
        DocumentExtractionError: If the PDF is password protected, damaged or
            otherwise unreadable.

    Note:
        Pages that are scanned images yield no text. They are reported through
        warnings rather than treated as blank, because "no text found" and
        "no text exists" are different problems for the user.
    """
    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except Exception as error:  # pymupdf raises several exception types.
        raise DocumentExtractionError(
            f"The PDF could not be opened. It may be corrupted. ({type(error).__name__})"
        ) from error

    page_texts: List[str] = []
    image_counts: List[int] = []
    warnings: List[str] = []

    try:
        if document.needs_pass:
            raise DocumentExtractionError(
                "This PDF is password protected. Please upload an unlocked copy."
            )

        if document.page_count == 0:
            raise DocumentExtractionError("The PDF contains no pages.")

        for index in range(document.page_count):
            try:
                page = document.load_page(index)
                # sort=True reads in natural reading order, not draw order.
                text = page.get_text("text", sort=True)
                images = len(page.get_images(full=True))
            except Exception as error:
                # One damaged page must not lose the rest of the document.
                text, images = "", 0
                warnings.append(
                    f"Page {index + 1} could not be read and was skipped "
                    f"({type(error).__name__})."
                )

            page_texts.append(text)
            image_counts.append(images)
    finally:
        document.close()

    return RawDocument(
        page_texts=page_texts,
        page_count=len(page_texts),
        image_counts=image_counts,
        warnings=warnings,
    )


def read_docx(data: bytes) -> RawDocument:
    """Read a DOCX file, preserving paragraph and heading order.

    Paragraphs and tables are read in true document order, so a clause inside
    a table is not moved to the end of the text.

    Args:
        data: Raw DOCX bytes.

    Returns:
        A :class:`RawDocument` with a single entry and ``page_count=None``,
        because a DOCX file does not store page boundaries.

    Raises:
        DocumentExtractionError: If the file cannot be parsed.
    """
    try:
        import docx  # Imported lazily so PDF/TXT work without python-docx.
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as error:  # pragma: no cover - dependency is installed
        raise DocumentExtractionError(
            "DOCX support requires the 'python-docx' package. "
            "Install it with: python -m pip install python-docx"
        ) from error

    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as error:
        raise DocumentExtractionError(
            f"The DOCX file could not be opened. It may be corrupted or may be "
            f"an older .doc file. ({type(error).__name__})"
        ) from error

    lines: List[str] = []
    warnings: List[str] = []
    heading_lines: List[str] = []

    # Walk the document body so paragraphs and tables stay in order.
    body = document.element.body
    for child in body.iterchildren():
        tag = child.tag.split("}")[-1]

        if tag == "p":
            paragraph = Paragraph(child, document)
            text = paragraph.text.strip()
            if not text:
                lines.append("")  # Blank line marks a paragraph break.
                continue

            style = (paragraph.style.name or "") if paragraph.style else ""
            if style.lower().startswith("heading") or style.lower() == "title":
                # Surround headings with blank lines so the segmenter sees
                # them as their own line even if the source was compact, and
                # record the text so the segmenter does not have to guess.
                lines.extend(["", text, ""])
                heading_lines.append(text)
            else:
                lines.append(text)

        elif tag == "tbl":
            # A blank line before the table stops its first row from being
            # absorbed into the preceding paragraph.
            lines.append("")
            table = Table(child, document)
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                # Drop repeated cells produced by horizontally merged cells.
                deduped = [c for i, c in enumerate(cells) if i == 0 or c != cells[i - 1]]
                row_text = " | ".join(c for c in deduped if c)
                if row_text:
                    lines.append(row_text)
            lines.append("")

    if not any(line.strip() for line in lines):
        warnings.append("The DOCX file contains no readable text.")

    return RawDocument(
        page_texts=["\n".join(lines)],
        page_count=None,  # Never invented for DOCX.
        image_counts=[0],
        warnings=warnings,
        heading_lines=heading_lines,
    )


def read_txt(data: bytes) -> RawDocument:
    """Read a UTF-8 text file.

    Args:
        data: Raw file bytes.

    Returns:
        A :class:`RawDocument` with a single entry and ``page_count=None``.

    Note:
        Undecodable bytes are replaced rather than raising, so a nearly-valid
        file is still usable. A warning records that this happened.
    """
    warnings: List[str] = []
    try:
        # "utf-8-sig" strips the byte-order mark Windows editors add.
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("utf-8", errors="replace")
        warnings.append(
            "The text file is not valid UTF-8. Unreadable characters were "
            "replaced, so some symbols may be incorrect."
        )

    return RawDocument(
        page_texts=[text],
        page_count=None,  # Never invented for TXT.
        image_counts=[0],
        warnings=warnings,
    )


def page_has_text_layer(text: str) -> bool:
    """Return ``True`` when a page yielded enough characters to be real text.

    Args:
        text: Extracted text of one page.

    Returns:
        ``False`` when the page is almost certainly a scanned image.
    """
    return len(text.strip()) >= MIN_CHARS_PER_TEXT_PAGE


def read_document(data: bytes, file_format: str) -> RawDocument:
    """Dispatch to the reader for ``file_format``.

    Args:
        data: Raw file bytes, already validated.
        file_format: ``"pdf"``, ``"docx"`` or ``"txt"``.

    Returns:
        The reader's :class:`RawDocument`.

    Raises:
        DocumentExtractionError: For an unsupported format or a parse failure.
    """
    readers = {"pdf": read_pdf, "docx": read_docx, "txt": read_txt}
    reader = readers.get(file_format)
    if reader is None:
        raise DocumentExtractionError(f"No reader available for '.{file_format}'.")
    return reader(data)
