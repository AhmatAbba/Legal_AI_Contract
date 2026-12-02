"""Text cleaning that removes formatting artefacts but never meaning.

The rule is the same one established in Phase 2: **clean the formatting, never
the meaning.** Legal text depends on words and symbols that generic NLP
pipelines routinely throw away.

Always preserved
----------------
* Modal and conditional words: *shall*, *must*, *may*, *not*, *except*,
  *unless*, *provided that*, *notwithstanding*.
* Monetary amounts and percentages: ``$1,000,000.50``, ``25%``.
* Notice periods: ``30 days``, ``thirty (30) days``.
* Section numbering: ``6.1``, ``(a)``, ``ARTICLE VII``.
* Redaction placeholders: ``[*]``, ``[***]``, ``[ * ]``.

Never applied
-------------
Lower-casing, stop-word removal, stemming, lemmatisation and punctuation
stripping. Each of these would destroy information the risk rules read.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Iterable, List, Sequence, Set

from legalguard.config import (
    HEADER_FOOTER_LINE_WINDOW,
    HEADER_FOOTER_REPEAT_RATIO,
    MIN_PAGES_FOR_HEADER_DETECTION,
)

# --- Artefacts ------------------------------------------------------------
# Control characters except tab/newline/carriage return.
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# Literal page markers used by EDGAR filings and some converters.
_PAGE_MARKER = re.compile(r"<\s*/?\s*PAGE\s*>|\[\s*PAGE\s*\d*\s*\]", re.IGNORECASE)

# Runs of dots, underscores or dashes used as form lines or separators.
# Asterisks are deliberately excluded so that "[***]" redactions survive.
_FILLER_RUN = re.compile(r"[._\-]{4,}")

# A line that is nothing but a page number: "7", "- 7 -", "Page 7", "Page 7 of 21".
_PAGE_NUMBER_LINE = re.compile(
    r"^\s*(?:-\s*)?(?:page\s+)?\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?(?:\s*-)?\s*$",
    re.IGNORECASE,
)

# A word hyphenated across a line break: "indemnifi-\ncation".
_HYPHEN_LINEBREAK = re.compile(r"(\w+)-[ \t]*\r?\n[ \t]*(\w+)")

# Three or more blank lines collapse to two (one paragraph break).
_EXCESS_BLANK_LINES = re.compile(r"\n{3,}")

# Spaces and tabs (but NOT newlines), for per-line tidying.
_INLINE_SPACE = re.compile(r"[ \t]+")

# Any whitespace run, for producing single-line normalised text.
_ANY_WHITESPACE = re.compile(r"\s+")


def join_hyphenated_linebreaks(text: str) -> str:
    """Re-join words split by a hyphen at the end of a line.

    PDF text extraction often yields ``"indemnifi-\\ncation"``. Joining it
    restores ``"indemnification"`` so the word is searchable.

    Two cases are left alone, because the hyphen is part of the term rather
    than a line-break artefact:

    * the second part starts with a capital letter - ``"Non-\\nCompete"``
      stays ``"Non-Compete"``;
    * the first part is purely digits - ``"30-\\nday"`` stays ``"30-day"``.

    Args:
        text: Text containing line breaks.

    Returns:
        Text with artefact hyphenation repaired.

    Example:
        >>> join_hyphenated_linebreaks("indemnifi-\\ncation")
        'indemnification'
        >>> join_hyphenated_linebreaks("Non-\\nCompete")
        'Non-Compete'
    """

    def _join(match: re.Match) -> str:
        first, second = match.group(1), match.group(2)
        if second[:1].isupper() or first.isdigit():
            return f"{first}-{second}"
        return f"{first}{second}"

    return _HYPHEN_LINEBREAK.sub(_join, text)


def remove_artefacts(text: str) -> str:
    """Remove control characters, page markers and filler runs.

    Section numbering, redaction markers, amounts and negation are untouched.

    Args:
        text: Raw extracted text.

    Returns:
        Text with formatting artefacts removed.
    """
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = _CONTROL_CHARS.sub(" ", cleaned)
    cleaned = _PAGE_MARKER.sub(" ", cleaned)
    cleaned = _FILLER_RUN.sub(" ", cleaned)
    return cleaned


def tidy_lines(text: str) -> str:
    """Trim each line and collapse runs of blank lines, keeping paragraphs.

    Line structure is preserved on purpose: the segmentation engine uses line
    starts to recognise headings such as ``"6.1 Limitation of Liability"``.

    Args:
        text: Text to tidy.

    Returns:
        Text with tidy lines and at most one blank line between paragraphs.
    """
    lines = [_INLINE_SPACE.sub(" ", line).strip() for line in text.splitlines()]
    joined = "\n".join(lines)
    return _EXCESS_BLANK_LINES.sub("\n\n", joined).strip()


def normalise_whitespace(text: str) -> str:
    """Collapse all whitespace into single spaces, producing one line.

    This is how ``normalized_text`` is built for analysis. The line-preserving
    ``original_text`` is kept alongside it so nothing is lost.

    Args:
        text: Text to normalise.

    Returns:
        Single-line text.

    Example:
        >>> normalise_whitespace("Liability shall\\n not exceed  $1,000,000.")
        'Liability shall not exceed $1,000,000.'
    """
    return _ANY_WHITESPACE.sub(" ", text).strip()


def is_page_number_line(line: str) -> bool:
    """Return ``True`` when a line contains nothing but a page number."""
    return bool(_PAGE_NUMBER_LINE.match(line))


def detect_repeated_lines(
    page_texts: Sequence[str],
    window: int = HEADER_FOOTER_LINE_WINDOW,
    ratio: float = HEADER_FOOTER_REPEAT_RATIO,
) -> Set[str]:
    """Find running headers and footers by looking for lines that repeat.

    Only the first and last few lines of each page are considered, so a clause
    that happens to recur in the body is never mistaken for a header.

    Args:
        page_texts: Text of each page, in order.
        window: How many lines at the top and bottom of a page to examine.
        ratio: Share of pages a line must appear on to count as a header.

    Returns:
        The set of lines judged to be running headers or footers. Empty when
        there are too few pages for the test to be reliable.

    Note:
        Requires at least :data:`~legalguard.config.MIN_PAGES_FOR_HEADER_DETECTION`
        pages. With one or two pages a repeated line is far more likely to be
        real content than a header.
    """
    if len(page_texts) < MIN_PAGES_FOR_HEADER_DETECTION:
        return set()

    counter: Counter = Counter()
    for page_text in page_texts:
        lines = [line.strip() for line in page_text.splitlines() if line.strip()]
        candidates = lines[:window] + lines[-window:]
        # A line is counted once per page, even if it appears twice on it.
        for line in set(candidates):
            counter[line] += 1

    threshold = max(2, int(len(page_texts) * ratio))
    return {line for line, count in counter.items() if count >= threshold}


def remove_repeated_lines(text: str, repeated: Iterable[str]) -> str:
    """Delete running headers, footers and bare page-number lines.

    Args:
        text: Page text to clean.
        repeated: Lines identified by :func:`detect_repeated_lines`.

    Returns:
        The page text without those lines.
    """
    repeated_set = set(repeated)
    kept: List[str] = [
        line
        for line in text.splitlines()
        if line.strip() not in repeated_set and not is_page_number_line(line)
    ]
    return "\n".join(kept)


def clean_page_text(text: str, repeated_lines: Iterable[str] = ()) -> str:
    """Run the full cleaning pipeline on one page, preserving line structure.

    Order matters: hyphenation is repaired *before* lines are tidied, because
    the repair looks for a hyphen immediately followed by a line break.

    Args:
        text: Raw text of a single page.
        repeated_lines: Running headers/footers to strip.

    Returns:
        Cleaned page text with paragraph structure intact.
    """
    cleaned = remove_artefacts(text)
    cleaned = join_hyphenated_linebreaks(cleaned)
    cleaned = remove_repeated_lines(cleaned, repeated_lines)
    return tidy_lines(cleaned)
