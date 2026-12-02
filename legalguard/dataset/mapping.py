"""Mapping from CUAD's 41 annotation categories to our 4 project categories.

Our project classifies clauses as **Termination**, **Liability**,
**Indemnification** or **Other**. CUAD uses a much finer-grained scheme, so
several CUAD categories collapse into one of ours.

Two rules are followed strictly:

1. The original CUAD label is **always preserved** in the ``original_label``
   column. Nothing is thrown away, so any mapping decision can be audited or
   reversed later.
2. A CUAD category is only mapped to Termination or Liability when it genuinely
   concerns that subject. CUAD has **no indemnification category at all**, so
   no CUAD clause is ever labelled Indemnification. Doing otherwise would mean
   inventing labels.
"""

from __future__ import annotations

from typing import Dict, FrozenSet, Optional

# --------------------------------------------------------------------------
# Our project's target categories
# --------------------------------------------------------------------------
TERMINATION = "Termination"
LIABILITY = "Liability"
INDEMNIFICATION = "Indemnification"
OTHER = "Other"

#: The four labels used in the processed dataset.
TARGET_CATEGORIES = (TERMINATION, LIABILITY, INDEMNIFICATION, OTHER)


# --------------------------------------------------------------------------
# CUAD categories that concern ending an agreement
# --------------------------------------------------------------------------
# "Termination For Convenience"        - a party may walk away without cause.
# "Notice Period To Terminate Renewal" - how much warning is needed.
# "Post-Termination Services"          - duties that survive termination.
TERMINATION_CATEGORIES: FrozenSet[str] = frozenset(
    {
        "Termination For Convenience",
        "Notice Period To Terminate Renewal",
        "Post-Termination Services",
    }
)

# --------------------------------------------------------------------------
# CUAD categories that concern financial exposure
# --------------------------------------------------------------------------
# "Cap On Liability"   - an explicit ceiling on damages.
# "Uncapped Liability" - exposure with no ceiling.
LIABILITY_CATEGORIES: FrozenSet[str] = frozenset(
    {
        "Cap On Liability",
        "Uncapped Liability",
    }
)

# --------------------------------------------------------------------------
# CUAD categories that are NOT clauses
# --------------------------------------------------------------------------
# These annotations extract entities and dates ("ACME Corp.", "1 June 2015"),
# not contractual obligations. Keeping them would fill the "Other" class with
# company names and dates and teach a classifier the wrong thing, so they are
# dropped. This is a deliberate, documented exclusion - not silent filtering.
METADATA_CATEGORIES: FrozenSet[str] = frozenset(
    {
        "Document Name",
        "Parties",
        "Agreement Date",
        "Effective Date",
        "Expiration Date",
    }
)


def map_cuad_category(cuad_category: str) -> Optional[str]:
    """Translate one CUAD category name into our project category.

    Args:
        cuad_category: The original CUAD label, e.g. ``"Cap On Liability"``.

    Returns:
        ``"Termination"``, ``"Liability"`` or ``"Other"``, or ``None`` when the
        category is metadata and should be dropped entirely.

        ``"Indemnification"`` is never returned: CUAD does not annotate it.

    Example:
        >>> map_cuad_category("Termination For Convenience")
        'Termination'
        >>> map_cuad_category("Parties") is None
        True
    """
    category = cuad_category.strip()

    if category in METADATA_CATEGORIES:
        return None
    if category in TERMINATION_CATEGORIES:
        return TERMINATION
    if category in LIABILITY_CATEGORIES:
        return LIABILITY
    return OTHER


def mapping_summary() -> Dict[str, object]:
    """Return the mapping rules as plain data, for documentation and tests."""
    return {
        "Termination": sorted(TERMINATION_CATEGORIES),
        "Liability": sorted(LIABILITY_CATEGORIES),
        "Indemnification": [],  # CUAD has no indemnification annotations.
        "Other": "every remaining CUAD category",
        "dropped_as_metadata": sorted(METADATA_CATEGORIES),
    }
