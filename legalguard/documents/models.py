"""Data structures describing an extracted contract.

These are plain, immutable :mod:`dataclasses`. They carry the *evidence* for
every finding: which document, which page, which characters. Anything the
pipeline could not determine is ``None`` rather than a guessed value - a DOCX
file genuinely has no page numbers, so inventing them would make a finding look
traceable when it is not.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass(frozen=True)
class PageText:
    """One page of a document, positioned inside the joined document text.

    Attributes:
        number: 1-based page number as it appears in the original PDF.
        text: Cleaned text of this page.
        char_start: Offset of this page's first character in the joined text.
        char_end: Offset just past this page's last character.
        has_text_layer: ``False`` when the page yielded almost no characters,
            which usually means it is a scanned image.
        image_count: Number of embedded images, used to tell "scanned page"
            apart from "genuinely blank page".
    """

    number: int
    text: str
    char_start: int
    char_end: int
    has_text_layer: bool = True
    image_count: int = 0


@dataclass(frozen=True)
class ExtractedClause:
    """A single clause, with full traceability back to the source document.

    Attributes:
        clause_id: Stable identifier within this document, e.g. ``"C0007"``.
        section_number: Detected numbering such as ``"6.1"`` or ``"VII"``.
            ``None`` when the contract has no visible numbering.
        section_title: Detected heading such as ``"Limitation of Liability"``.
            ``None`` when no heading was found.
        original_text: The text exactly as extracted, line breaks preserved.
        normalized_text: Whitespace-normalised single-line version, used for
            analysis. Legal terminology, negation, amounts and ``[*]``
            redaction markers are preserved in both.
        page_start: First page the clause appears on. ``None`` for formats
            without pages (DOCX, TXT).
        page_end: Last page the clause appears on. Differs from ``page_start``
            when a clause runs across a page break.
        document_name: Original file name.
        character_start: Offset of the clause in the joined document text.
        character_end: Offset just past the clause.
        extraction_warnings: Problems noticed for this specific clause.
        parent_section: Heading of the enclosing section, kept so a
            sub-clause can be traced to its parent article.
        sub_segments: Sentence-level units inside this clause. Phase 4 can
            classify at this finer granularity, which matches how CUAD spans
            are annotated, while findings stay reported per clause.
    """

    clause_id: str
    section_number: Optional[str]
    section_title: Optional[str]
    original_text: str
    normalized_text: str
    page_start: Optional[int]
    page_end: Optional[int]
    document_name: str
    character_start: int
    character_end: int
    extraction_warnings: Tuple[str, ...] = ()
    parent_section: Optional[str] = None
    sub_segments: Tuple[str, ...] = ()

    @property
    def word_count(self) -> int:
        """Number of words in the normalised text."""
        return len(self.normalized_text.split())

    @property
    def spans_pages(self) -> bool:
        """``True`` when the clause continues across a page break."""
        return (
            self.page_start is not None
            and self.page_end is not None
            and self.page_end > self.page_start
        )

    @property
    def page_label(self) -> str:
        """Human-readable page reference, e.g. ``"3"``, ``"3-4"`` or ``"n/a"``."""
        if self.page_start is None:
            return "n/a"
        if self.page_end is not None and self.page_end != self.page_start:
            return f"{self.page_start}-{self.page_end}"
        return str(self.page_start)

    @property
    def heading(self) -> str:
        """Best available description of where the clause sits."""
        parts = [p for p in (self.section_number, self.section_title) if p]
        return " ".join(parts) if parts else "(no heading detected)"


@dataclass
class ExtractedDocument:
    """The complete result of processing one uploaded file.

    Attributes:
        document_name: Original file name.
        file_format: ``"pdf"``, ``"docx"`` or ``"txt"``.
        page_count: Number of pages, or ``None`` for formats without pages.
            **Never invented** for DOCX or TXT.
        pages: Per-page text and offsets. A single synthetic entry for
            page-less formats, whose ``number`` is still reported as ``None``
            at the clause level.
        full_text: The cleaned text of the whole document.
        clauses: Segmented clauses, in document order.
        warnings: Document-level problems, e.g. a scanned page.
        has_text_layer: ``False`` when no usable text could be extracted at all.
    """

    document_name: str
    file_format: str
    page_count: Optional[int]
    pages: List[PageText]
    full_text: str
    clauses: List[ExtractedClause] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    has_text_layer: bool = True

    @property
    def word_count(self) -> int:
        """Total number of words in the document."""
        return len(self.full_text.split())

    @property
    def character_count(self) -> int:
        """Total number of characters in the cleaned document text."""
        return len(self.full_text)

    @property
    def clause_count(self) -> int:
        """Number of segmented clauses."""
        return len(self.clauses)

    @property
    def empty_pages(self) -> List[int]:
        """Page numbers that produced no usable text layer."""
        return [page.number for page in self.pages if not page.has_text_layer]

    @property
    def cross_page_clauses(self) -> List[ExtractedClause]:
        """Clauses that continue across a page break."""
        return [clause for clause in self.clauses if clause.spans_pages]

    def summary(self) -> dict:
        """Return document facts for display in the user interface."""
        return {
            "Document": self.document_name,
            "Format": self.file_format.upper(),
            "Pages": self.page_count if self.page_count is not None else "n/a",
            "Words": self.word_count,
            "Characters": self.character_count,
            "Clauses extracted": self.clause_count,
            "Clauses crossing pages": len(self.cross_page_clauses),
            "Pages without text layer": len(self.empty_pages),
        }
