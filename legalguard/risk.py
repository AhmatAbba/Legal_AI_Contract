"""Transparent, rule-based risk assessment against the illustrative playbook.

Risk is assessed *separately* from classification. The classifier answers
"what kind of clause is this?"; this module answers "does the wording match the
playbook rule for that kind?".

The rules are plain regular expressions on purpose: a reviewer can read them and
understand exactly why a clause was flagged, which a black-box model cannot
offer.

Risk levels
-----------
``High``
    The wording clearly deviates from the example playbook rule.
``Review``
    The rules could not confirm compliance either way - a human must look.
``Low``
    The wording appears to match the example rule. This is **not** a statement
    that the clause is safe or lawful.
"""

from __future__ import annotations

import re
from typing import Tuple

from legalguard.config import MIN_NOTICE_DAYS

#: A ``(risk_level, human_readable_reason)`` pair.
Assessment = Tuple[str, str]

# --- Shared patterns -------------------------------------------------------
# Words that signal a carve-out or exception, which the baseline cannot evaluate.
_EXCEPTIONS = re.compile(r"except|unless|notwithstanding|subject to")
_MUTUAL = re.compile(r"either party|each party|both parties")

# --- Termination patterns --------------------------------------------------
_NO_NOTICE = re.compile(
    r"without (?:any |prior |written )*notice"
    r"|no notice (?:is )?required"
    r"|without (?:giving|providing) notice"
)
_NOTICE_DAYS = re.compile(r"\b(\d+)\s*[- ]?\s*days?\b")
# Termination also treats "immediate" as a carve-out worth reviewing.
_TERMINATION_EXCEPTIONS = re.compile(
    r"except|unless|immediate|breach|subject to|notwithstanding"
)

# --- Liability patterns ----------------------------------------------------
# The (?<!not ) look-behind prevents "not unlimited liability" matching.
_UNCAPPED_LIABILITY = re.compile(
    r"(?<!not )\bunlimited liability\b"
    r"|\bliability (?:is|shall be) unlimited\b"
    r"|\bno (?:financial )?(?:cap|limit) on (?:financial )?liability\b"
    r"|\bliability (?:is|shall) not be limited\b"
)
_CAP_WORDING = re.compile(r"not exceed|limited to|capped at|maximum liability")
_CAP_AMOUNT = re.compile(r"\d|fees paid|contract value")

# --- Indemnification patterns ----------------------------------------------
_BROAD_INDEMNITY = re.compile(
    r"regardless of fault|regardless of negligence"
    r"|all claims of any kind|any and all losses"
)
_THIRD_PARTY_CLAIMS = re.compile(r"third[- ]party claims")
_FAULT_BASED = re.compile(r"negligence|breach|fault")


def assess(kind: str, text: str) -> Assessment:
    """Compare one clause against its playbook rule.

    Args:
        kind: Clause type from the classifier (``"Termination"``,
            ``"Liability"``, ``"Indemnification"`` or ``"Unclassified"``).
        text: The original clause text.

    Returns:
        A ``(risk_level, reason)`` tuple. ``risk_level`` is ``"High"``,
        ``"Review"`` or ``"Low"``; ``reason`` explains the finding in plain
        English so the user can verify it manually.

    Example:
        >>> assess("Termination", "Either party may terminate with 10 days notice.")[0]
        'High'
    """
    # Normalise to lowercase single-spaced text so the patterns stay simple.
    normalised = " ".join(text.lower().split())

    if kind == "Termination":
        return _assess_termination(normalised)
    if kind == "Liability":
        return _assess_liability(normalised)
    if kind == "Indemnification":
        return _assess_indemnification(normalised)

    return "Review", "No reliable target-clause match; inspect this text manually."


def _assess_termination(text: str) -> Assessment:
    """Playbook rule: at least 30 days' notice, applied mutually."""
    if _NO_NOTICE.search(text):
        return (
            "High",
            "Termination without notice detected; check whether a valid exception applies.",
        )

    days_match = _NOTICE_DAYS.search(text)
    if days_match and "notice" in text:
        if int(days_match.group(1)) < MIN_NOTICE_DAYS:
            return (
                "High",
                f"Notice period is below the illustrative {MIN_NOTICE_DAYS}-day threshold.",
            )
        # A mutual notice period with no carve-outs matches the example rule.
        if _MUTUAL.search(text) and not _TERMINATION_EXCEPTIONS.search(text):
            return "Low", "Mutual notice period appears to meet the example playbook."

    return "Review", "Notice period, mutuality or exceptions need manual verification."


def _assess_liability(text: str) -> Assessment:
    """Playbook rule: liability carries an explicit financial cap."""
    if _UNCAPPED_LIABILITY.search(text):
        return (
            "High",
            "Possible uncapped liability; compare against the liability-cap rule.",
        )

    # A cap only counts if an actual amount or basis is stated and nothing is carved out.
    if (
        _CAP_WORDING.search(text)
        and _CAP_AMOUNT.search(text)
        and not _EXCEPTIONS.search(text)
    ):
        return "Low", "An explicit cap appears present; verify scope and exceptions."

    return "Review", "A clear financial cap could not be confirmed by the baseline rules."


def _assess_indemnification(text: str) -> Assessment:
    """Playbook rule: mutual indemnity, limited to third-party claims and fault."""
    if _BROAD_INDEMNITY.search(text):
        return (
            "High",
            "Broad indemnity wording detected; review scope and allocation of responsibility.",
        )

    if (
        _MUTUAL.search(text)
        and _THIRD_PARTY_CLAIMS.search(text)
        and _FAULT_BASED.search(text)
        and not _EXCEPTIONS.search(text)
    ):
        return "Low", "Mutual, limited indemnity appears consistent with the example rule."

    return "Review", "Scope, fault and mutuality require manual verification."
