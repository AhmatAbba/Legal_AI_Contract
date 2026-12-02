"""Text cleaning, deduplication and validation for the clause dataset.

Design principle: **clean the formatting, never the meaning.**

Legal text is unusually sensitive to "standard" NLP preprocessing. The steps
below are deliberately *not* applied, because each one would destroy
information the risk rules depend on:

=========================  ====================================================
Common step                Why we skip it
=========================  ====================================================
Lower-casing               Kept as-is for display; the classifier lower-cases
                           internally when it needs to.
Stop-word removal          Would delete "not", "no", "shall not" - the exact
                           words that reverse a clause's meaning.
Stemming / lemmatisation   Would merge "indemnify", "indemnified" and
                           "indemnification" and mangle legal terms of art.
Punctuation stripping      Would delete "$", "%" and decimal points, destroying
                           monetary caps such as "$1,000,000".
Number removal             Would destroy notice periods ("30 days") and caps.
=========================  ====================================================

So cleaning is limited to formatting artefacts: control characters, page
markers and irregular whitespace.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Sequence

import pandas as pd

from legalguard.dataset.mapping import TARGET_CATEGORIES

#: Columns every processed dataset file must contain, in order.
REQUIRED_COLUMNS: List[str] = [
    "clause_id",
    "contract_id",
    "clause_text",
    "clause_type",
    "original_label",
    "source",
    "is_synthetic",
]

#: Clauses shorter than this (in words) are dropped as fragments, matching the
#: MIN_CLAUSE_WORDS rule already used by the Phase 1 analyser.
MIN_CLAUSE_WORDS: int = 5

# --- Formatting artefacts to remove ---------------------------------------
# EDGAR filings (CUAD's source) contain literal page markers.
_PAGE_MARKER = re.compile(r"<\s*PAGE\s*>|\[\s*PAGE\s*\d*\s*\]", re.IGNORECASE)
# Long runs of dots/underscores/dashes used as form lines or separators.
_FILLER_RUN = re.compile(r"[._\-]{4,}")
# Control characters (form feed, vertical tab, etc.) except normal whitespace.
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Any run of whitespace, including newlines.
_WHITESPACE = re.compile(r"\s+")


def clean_clause_text(text: str) -> str:
    """Normalise formatting while preserving every meaning-bearing character.

    Args:
        text: Raw annotated clause text.

    Returns:
        The cleaned single-line text. Monetary amounts, percentages, numbers,
        negations and legal terminology are left untouched.

    Example:
        >>> clean_clause_text("Liability  shall\\n not exceed  $1,000,000.")
        'Liability shall not exceed $1,000,000.'
    """
    if not isinstance(text, str):
        return ""

    # NFKC turns typographic look-alikes (curly quotes, non-breaking spaces,
    # full-width digits) into their plain ASCII equivalents.
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = _CONTROL_CHARS.sub(" ", cleaned)
    cleaned = _PAGE_MARKER.sub(" ", cleaned)
    cleaned = _FILLER_RUN.sub(" ", cleaned)
    cleaned = _WHITESPACE.sub(" ", cleaned)
    return cleaned.strip()


def normalise_for_comparison(text: str) -> str:
    """Produce a comparison key used only for duplicate detection.

    Lower-cases and strips punctuation so that two clauses differing solely in
    formatting are recognised as the same text. The result is **never stored**
    in the dataset - it exists purely to compare records.

    Args:
        text: Cleaned clause text.

    Returns:
        A normalised key string.
    """
    key = text.lower()
    key = re.sub(r"[^a-z0-9$%\s]", " ", key)
    return _WHITESPACE.sub(" ", key).strip()


def word_count(text: str) -> int:
    """Count whitespace-separated words in ``text``."""
    return len(text.split())


def drop_short_and_empty(frame: pd.DataFrame,
                         min_words: int = MIN_CLAUSE_WORDS) -> pd.DataFrame:
    """Remove empty records and fragments too short to be a clause.

    Args:
        frame: Dataset with a ``clause_text`` column.
        min_words: Minimum number of words required to keep a record.

    Returns:
        A new filtered DataFrame.
    """
    non_empty = frame["clause_text"].str.strip().ne("")
    long_enough = frame["clause_text"].map(word_count) >= min_words
    return frame.loc[non_empty & long_enough].copy()


def deduplicate(frame: pd.DataFrame) -> pd.DataFrame:
    """Remove repeated clause texts, keeping the first occurrence.

    Identical boilerplate appears in many contracts. Keeping duplicates would
    both inflate the statistics and let the *same sentence* appear in two
    different splits, which is a form of data leakage.

    Args:
        frame: Dataset with a ``clause_text`` column.

    Returns:
        A new DataFrame with a ``_dedup_key`` helper column removed.
    """
    working = frame.copy()
    working["_dedup_key"] = working["clause_text"].map(normalise_for_comparison)
    working = working.drop_duplicates(subset="_dedup_key", keep="first")
    return working.drop(columns="_dedup_key")


def assign_clause_ids(frame: pd.DataFrame, prefix: str = "CL") -> pd.DataFrame:
    """Give every record a stable, unique identifier such as ``CL000001``."""
    working = frame.reset_index(drop=True).copy()
    working["clause_id"] = [f"{prefix}{i + 1:06d}" for i in range(len(working))]
    return working


def handle_missing_values(frame: pd.DataFrame) -> pd.DataFrame:
    """Fill or drop missing values so the output never contains NaN.

    Rows missing a clause text or a label are **dropped** - they cannot be
    repaired. Missing optional metadata is filled with an explicit
    ``"unknown"`` marker rather than being left blank, so that a missing value
    is always visible rather than silent.

    Args:
        frame: Dataset to repair.

    Returns:
        A new DataFrame with no missing values in the required columns.
    """
    working = frame.copy()

    # Essential fields: a record without these is unusable.
    working = working.dropna(subset=["clause_text", "clause_type"])

    # Optional metadata: record the gap explicitly.
    for column in ("contract_id", "original_label", "source"):
        if column in working.columns:
            working[column] = working[column].fillna("unknown").replace("", "unknown")

    if "answer_start" in working.columns:
        # -1 means "offset not applicable" (used by synthetic examples).
        working["answer_start"] = working["answer_start"].fillna(-1).astype(int)

    if "is_synthetic" in working.columns:
        working["is_synthetic"] = working["is_synthetic"].fillna(False).astype(bool)

    return working


def validate_dataset(frame: pd.DataFrame,
                     min_words: int = MIN_CLAUSE_WORDS) -> Dict[str, object]:
    """Check the processed dataset and raise if it is not usable.

    Args:
        frame: The processed dataset.
        min_words: Minimum clause length that was applied.

    Returns:
        A dictionary of validation facts (row count, class counts, and so on).

    Raises:
        ValueError: If any required column is missing, a required value is
            null, a label is unknown, an id is duplicated, or a duplicate
            clause text survived deduplication.
    """
    problems: List[str] = []

    missing_columns = [c for c in REQUIRED_COLUMNS if c not in frame.columns]
    if missing_columns:
        # Without the columns no further check is meaningful.
        raise ValueError(f"Missing required columns: {missing_columns}")

    if frame.empty:
        raise ValueError("Processed dataset is empty.")

    for column in REQUIRED_COLUMNS:
        null_count = int(frame[column].isna().sum())
        if null_count:
            problems.append(f"column '{column}' has {null_count} missing values")

    unknown_labels = set(frame["clause_type"]) - set(TARGET_CATEGORIES)
    if unknown_labels:
        problems.append(f"unexpected clause_type values: {sorted(unknown_labels)}")

    duplicate_ids = int(frame["clause_id"].duplicated().sum())
    if duplicate_ids:
        problems.append(f"{duplicate_ids} duplicate clause_id values")

    duplicate_text = int(
        frame["clause_text"].map(normalise_for_comparison).duplicated().sum()
    )
    if duplicate_text:
        problems.append(f"{duplicate_text} duplicate clause_text values")

    too_short = int((frame["clause_text"].map(word_count) < min_words).sum())
    if too_short:
        problems.append(f"{too_short} clauses shorter than {min_words} words")

    if problems:
        raise ValueError("Dataset validation failed: " + "; ".join(problems))

    return {
        "rows": int(len(frame)),
        "contracts": int(frame["contract_id"].nunique()),
        "class_counts": frame["clause_type"].value_counts().to_dict(),
        "synthetic_rows": int(frame["is_synthetic"].sum()),
        "real_rows": int((~frame["is_synthetic"]).sum()),
        "duplicate_texts": 0,
        "missing_values": 0,
    }


def order_columns(frame: pd.DataFrame,
                  extra: Sequence[str] = ()) -> pd.DataFrame:
    """Return the frame with required columns first, then the extras present."""
    tail = [c for c in extra if c in frame.columns]
    rest = [c for c in frame.columns if c not in REQUIRED_COLUMNS and c not in tail]
    return frame[REQUIRED_COLUMNS + tail + rest]
