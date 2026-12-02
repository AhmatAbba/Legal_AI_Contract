"""Intelligent clause segmentation.

The job: turn one long contract into clause-sized units that a lawyer would
recognise as clauses, while recording where each came from.

Strategy, in three layers
-------------------------
1. **Structure first.** Lines are examined for headings - ``ARTICLE VII —
   INDEMNIFICATION``, ``6.1 Limitation of Liability``, ``Section 5 —
   Termination``, ``(a)`` sub-clauses, and ALL-CAPS titles. A heading starts a
   new section and gives it a number and a title.
2. **Paragraphs second.** A section longer than
   :data:`~legalguard.config.MAX_SECTION_WORDS` is divided at paragraph breaks,
   so one long article does not become one unreadable clause.
3. **Sentences last.** A paragraph that is still too long is grouped into
   sentences - but conditions are never cut apart (see
   :func:`split_sentences`).

Contracts with no visible structure fall straight through to layers 2 and 3,
so the engine does not depend on headings existing.

Everything works on character offsets into the whole document, which is what
lets a clause that continues across a page break stay in one piece.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import AbstractSet, List, Optional, Tuple

from legalguard.config import MAX_SECTION_WORDS, MIN_CLAUSE_WORDS

# --------------------------------------------------------------------------
# Heading patterns
# --------------------------------------------------------------------------
# "ARTICLE VII — INDEMNIFICATION", "Section 5 - Termination", "SCHEDULE 2"
_KEYWORD_HEADING = re.compile(
    r"^(ARTICLE|SECTION|CLAUSE|SCHEDULE|APPENDIX|EXHIBIT|ANNEX)\s+"
    r"(\d+(?:\.\d+)*|[IVXLCDM]{1,7}|[A-Z])"
    r"\s*[-–—:.)]?\s*(.*)$",
    re.IGNORECASE,
)

# "6.1 Limitation of Liability" - a multi-part number needs no punctuation.
_DOTTED_HEADING = re.compile(r"^(\d+(?:\.\d+)+)\s*[.)]?\s+(.*)$")

# "1. Termination." - a single number must be followed by "." or ")".
_NUMBERED_HEADING = re.compile(r"^(\d{1,3})\s*[.)]\s+(.*)$")

# "(IV) Indemnities" - upper-case roman numeral in brackets or with punctuation.
_ROMAN_HEADING = re.compile(r"^\(?([IVXLCDM]{1,7})\)\s*(.*)$|^([IVXLCDM]{1,7})\.\s+(.*)$")

# "(a) ..." or "(iv) ..." - lettered and lower-case roman sub-clauses.
_LETTERED_HEADING = re.compile(r"^\(([a-z]{1,4}|[A-Z])\)\s+(.*)$")

# "INDEMNIFICATION" alone on a line.
_ALLCAPS_HEADING = re.compile(r"^[A-Z][A-Z0-9 ,'&/()\-]{3,80}$")

# --------------------------------------------------------------------------
# Sentence splitting
# --------------------------------------------------------------------------
# A full stop after one of these is an abbreviation, not a sentence end.
_ABBREVIATIONS = {
    "no", "nos", "inc", "ltd", "llc", "llp", "plc", "co", "corp", "cos",
    "art", "arts", "sec", "secs", "cl", "para", "paras", "fig", "ch",
    "v", "vs", "e.g", "i.e", "etc", "al", "approx", "dept", "est",
    "mr", "mrs", "ms", "dr", "prof", "jr", "sr", "st", "ave", "u.s", "u.k",
}

# A fragment starting with one of these continues the previous sentence.
_CONTINUATION_STARTERS = (
    "provided", "unless", "except", "subject to", "notwithstanding",
    "including", "but", "and", "or", "however", "whereas", "thereafter",
)

# Candidate sentence break: ".", "!" or "?" followed by space and a capital,
# an opening bracket or a quotation mark.
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"“\[])")

#: A blank line separates paragraphs.
_PARAGRAPH_BREAK = re.compile(r"\n[ \t]*\n")


@dataclass(frozen=True)
class RawClause:
    """A segmented unit, described by offsets into the full document text.

    Attributes:
        section_number: Detected numbering, or ``None``.
        section_title: Detected heading text, or ``None``.
        parent_section: Enclosing heading, or ``None``.
        char_start: Offset of the first character in the full text.
        char_end: Offset just past the last character.
    """

    section_number: Optional[str]
    section_title: Optional[str]
    parent_section: Optional[str]
    char_start: int
    char_end: int


@dataclass(frozen=True)
class Heading:
    """A heading detected on one line."""

    number: Optional[str]
    title: Optional[str]
    level: int

    def display(self) -> str:
        """Readable form, e.g. ``"6.1 Limitation of Liability"``."""
        return " ".join(p for p in (self.number, self.title) if p).strip()


def detect_heading(
    line: str, known_headings: AbstractSet[str] = frozenset()
) -> Optional[Heading]:
    """Recognise a heading at the start of a line.

    Args:
        line: A single stripped line of contract text.
        known_headings: Lines the file format itself declares to be headings.
            DOCX records this in the paragraph style, which beats guessing
            from the text - ``"Termination"`` looks like ordinary prose but is
            a real heading when Word says so.

    Returns:
        A :class:`Heading`, or ``None`` when the line is ordinary body text.

    Example:
        >>> detect_heading("ARTICLE VII - INDEMNIFICATION").number
        'VII'
        >>> detect_heading("6.1 Limitation of Liability").title
        'Limitation of Liability'
        >>> detect_heading("30 days written notice is required.") is None
        True
    """
    stripped = line.strip()
    if not stripped or len(stripped) > 200:
        return None

    # --- "ARTICLE VII - INDEMNIFICATION" ---------------------------------
    match = _KEYWORD_HEADING.match(stripped)
    if match:
        keyword, number, title = match.group(1), match.group(2), match.group(3)
        level = 1 if keyword.upper() in {"ARTICLE", "SECTION", "CLAUSE"} else 1
        return Heading(number=number, title=_clean_title(title) or None, level=level)

    # --- "6.1 Limitation of Liability" -----------------------------------
    match = _DOTTED_HEADING.match(stripped)
    if match and _looks_like_title(match.group(2)):
        number = match.group(1)
        return Heading(
            number=number,
            title=_clean_title(match.group(2)) or None,
            level=number.count(".") + 1,
        )

    # --- "1. Termination." ------------------------------------------------
    match = _NUMBERED_HEADING.match(stripped)
    if match and _looks_like_title(match.group(2)):
        return Heading(
            number=match.group(1),
            title=_clean_title(match.group(2)) or None,
            level=1,
        )

    # --- "(IV) ..." or "IV. ..." -----------------------------------------
    match = _ROMAN_HEADING.match(stripped)
    if match:
        number = match.group(1) or match.group(3)
        title = match.group(2) if match.group(1) else match.group(4)
        if number and _looks_like_title(title or ""):
            return Heading(number=number, title=_clean_title(title or "") or None, level=1)

    # --- "(a) ..." --------------------------------------------------------
    # A lettered sub-clause carries no separate title: the text after the
    # marker is the clause body, so recording it as a "title" would duplicate
    # the body and misreport the document's structure.
    match = _LETTERED_HEADING.match(stripped)
    if match:
        return Heading(number=f"({match.group(1)})", title=None, level=3)

    # --- "INDEMNIFICATION" ------------------------------------------------
    if (
        _ALLCAPS_HEADING.match(stripped)
        and len(stripped.split()) <= 10
        and not stripped.endswith(".")
    ):
        return Heading(number=None, title=stripped, level=1)

    # --- Declared by the file format itself (DOCX heading style) ----------
    if stripped in known_headings:
        return Heading(number=None, title=stripped, level=1)

    return None


def _looks_like_title(remainder: str) -> bool:
    """Return ``True`` when text after a number could be a heading or clause.

    Guards against treating ``"2.5 million dollars"`` as a heading: a genuine
    heading or clause starts with a capital letter, a bracket or a quote.
    """
    text = remainder.strip()
    if not text:
        return True  # A bare number on its own line is a heading.
    return bool(re.match(r'^[A-Z("“\[]', text))


def _clean_title(title: str) -> str:
    """Tidy a detected heading title.

    A heading line often continues into the clause body (``"1. Termination.
    The supplier may..."``). Only the leading title part is kept, and only
    when it is short enough to really be a title.
    """
    text = title.strip().strip("-–—:").strip()
    if not text:
        return ""

    # Keep only up to the first sentence-ending period, if it is short.
    first_stop = text.find(". ")
    if first_stop != -1:
        candidate = text[:first_stop].strip()
        if len(candidate.split()) <= 10:
            return candidate
        return ""

    if len(text.split()) <= 12:
        return text.rstrip(".")
    return ""


def split_sentences(text: str) -> List[str]:
    """Split text into sentences without cutting legal conditions apart.

    Two safeguards distinguish this from a naive ``split(".")``:

    * A full stop after a known abbreviation (``No.``, ``Inc.``, ``e.g.``) or
      after a single initial is not a sentence end.
    * A fragment beginning with a continuation word (*provided*, *unless*,
      *except*, *notwithstanding*) is re-joined to the previous sentence,
      because such a fragment carries the condition that qualifies it.

    Args:
        text: Single-line or multi-line text.

    Returns:
        A list of sentences. Never empty for non-empty input.

    Example:
        >>> split_sentences("Pay within 30 days. Provided that notice is given.")
        ['Pay within 30 days. Provided that notice is given.']
    """
    if not text.strip():
        return []

    pieces = _SENTENCE_BREAK.split(text)
    sentences: List[str] = []

    for piece in pieces:
        piece = piece.strip()
        if not piece:
            continue

        if sentences and _should_rejoin(sentences[-1], piece):
            sentences[-1] = f"{sentences[-1]} {piece}"
        else:
            sentences.append(piece)

    return sentences


def _should_rejoin(previous: str, current: str) -> bool:
    """Decide whether ``current`` continues ``previous`` rather than starting anew."""
    lowered = current.lower()
    if lowered.startswith(_CONTINUATION_STARTERS):
        return True

    # Find the token before the full stop that ended the previous fragment.
    match = re.search(r"([A-Za-z.]+)\.$", previous.strip())
    if match:
        token = match.group(1).lower().rstrip(".")
        if token in _ABBREVIATIONS:
            return True
        if len(token) == 1:  # A single initial, e.g. "J." in a name.
            return True

    return False


def _split_offsets(text: str, start: int, end: int) -> List[Tuple[int, int]]:
    """Divide one section into analysis units, returning absolute offsets.

    Paragraph breaks are tried first; any paragraph still longer than
    :data:`~legalguard.config.MAX_SECTION_WORDS` is grouped into sentences.
    """
    body = text[start:end]

    # Paragraph breaks are always clause boundaries, not just a fallback for
    # over-long sections. In a contract with no numbering, the blank line
    # between paragraphs is the only clause boundary there is.
    offsets: List[Tuple[int, int]] = []
    cursor = start

    for paragraph in _PARAGRAPH_BREAK.split(body):
        if not paragraph.strip():
            cursor += len(paragraph) + 2
            continue

        # Locate this paragraph precisely inside the document text.
        found = text.find(paragraph, cursor, end)
        if found == -1:
            found = cursor
        paragraph_start = found
        paragraph_end = paragraph_start + len(paragraph)
        cursor = paragraph_end

        if len(paragraph.split()) <= MAX_SECTION_WORDS:
            offsets.append((paragraph_start, paragraph_end))
            continue

        # Still too long: group sentences up to the word budget.
        inner = paragraph_start
        group_start: Optional[int] = None
        group_words = 0

        for sentence in split_sentences(paragraph):
            position = text.find(sentence, inner, paragraph_end)
            if position == -1:
                position = inner
            sentence_end = position + len(sentence)
            inner = sentence_end

            if group_start is None:
                group_start = position
                group_words = 0

            group_words += len(sentence.split())
            if group_words >= MAX_SECTION_WORDS:
                offsets.append((group_start, sentence_end))
                group_start = None

        if group_start is not None:
            offsets.append((group_start, paragraph_end))

    return offsets or [(start, end)]


def segment_document(
    text: str, known_headings: AbstractSet[str] = frozenset()
) -> List[RawClause]:
    """Segment a whole contract into clause units.

    Args:
        text: The cleaned full text of the document, with line breaks intact.
        known_headings: Lines the file format declared to be headings (DOCX).

    Returns:
        A list of :class:`RawClause` in document order. Units shorter than
        :data:`~legalguard.config.MIN_CLAUSE_WORDS` words are dropped as noise
        (page furniture, stray numbering).

    Note:
        Because this works on the *whole* document rather than page by page, a
        clause continuing across a page break stays a single unit.
    """
    if not text.strip():
        return []

    # --- Pass 1: find headings and the span each one governs ---------------
    sections: List[Tuple[Optional[Heading], Optional[str], int, int]] = []
    heading_stack: List[Heading] = []

    current_heading: Optional[Heading] = None
    current_parent: Optional[str] = None
    current_start = 0
    offset = 0
    found_any_heading = False

    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        heading = detect_heading(stripped, known_headings) if stripped else None

        if heading is not None:
            found_any_heading = True
            # Close the section that was open before this heading.
            if offset > current_start:
                sections.append((current_heading, current_parent, current_start, offset))

            # Maintain the hierarchy so a sub-clause knows its parent article.
            while heading_stack and heading_stack[-1].level >= heading.level:
                heading_stack.pop()
            current_parent = heading_stack[-1].display() if heading_stack else None
            heading_stack.append(heading)

            current_heading = heading
            current_start = offset

        offset += len(line)

    if offset > current_start:
        sections.append((current_heading, current_parent, current_start, offset))

    # --- No structure at all: treat the document as one span --------------
    if not found_any_heading:
        sections = [(None, None, 0, len(text))]

    # --- Pass 2: divide long sections and build the final units -----------
    clauses: List[RawClause] = []

    for heading, parent, start, end in sections:
        for unit_start, unit_end in _split_offsets(text, start, end):
            snippet = text[unit_start:unit_end]
            if len(snippet.split()) < MIN_CLAUSE_WORDS:
                continue

            clauses.append(
                RawClause(
                    section_number=heading.number if heading else None,
                    section_title=heading.title if heading else None,
                    parent_section=parent,
                    char_start=unit_start,
                    char_end=unit_end,
                )
            )

    return clauses
