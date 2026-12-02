"""Dataset preparation for LegalGuard AI (Phase 2).

Turns the Contract Understanding Atticus Dataset (CUAD v1, CC BY 4.0) plus
clearly-flagged synthetic indemnification examples into a clean, split,
validated clause dataset.

Typical use::

    python scripts/prepare_dataset.py --download

See ``docs/dataset_documentation.md`` for sources, licences and limitations.
"""

from legalguard.dataset.build import build_dataset
from legalguard.dataset.mapping import TARGET_CATEGORIES, map_cuad_category
from legalguard.dataset.preprocessing import clean_clause_text, validate_dataset
from legalguard.dataset.splits import check_no_leakage, split_by_contract

__all__ = [
    "build_dataset",
    "map_cuad_category",
    "TARGET_CATEGORIES",
    "clean_clause_text",
    "validate_dataset",
    "split_by_contract",
    "check_no_leakage",
]
