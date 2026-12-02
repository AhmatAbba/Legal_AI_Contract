"""The end-to-end dataset build pipeline.

Order of operations (each step is a small, testable function):

1. Parse every annotated span out of ``CUAD_v1.json``.
2. Map each CUAD category to one of our four categories; drop metadata
   categories such as "Parties".
3. Clean formatting without touching meaning.
4. Drop empty records and fragments shorter than five words.
5. Append the clearly-flagged synthetic indemnification examples.
6. Remove duplicate clause texts (keeping the real CUAD copy first).
7. Fill or drop missing values.
8. Give every record a stable ``clause_id``.
9. Split by contract - real and synthetic handled separately.
10. Validate the result and check for leakage.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Tuple

import pandas as pd

from legalguard.dataset import cuad as cuad_module
from legalguard.dataset.mapping import INDEMNIFICATION, map_cuad_category
from legalguard.dataset.preprocessing import (
    assign_clause_ids,
    clean_clause_text,
    deduplicate,
    drop_short_and_empty,
    handle_missing_values,
    order_columns,
    validate_dataset,
)
from legalguard.dataset.splits import check_no_leakage, split_by_contract
from legalguard.dataset.synthetic import (
    SYNTHETIC_SOURCE,
    build_synthetic_indemnification,
)

#: Extra columns kept after the seven required ones.
EXTRA_COLUMNS = ("answer_start", "licence", "split")


def extract_real_clauses(cuad_json: Dict[str, object]) -> pd.DataFrame:
    """Turn the raw CUAD JSON into a clause table with our category labels.

    Args:
        cuad_json: The parsed ``CUAD_v1.json`` object.

    Returns:
        A DataFrame of real clauses. Metadata categories (Parties, dates,
        document name) are excluded because their annotations are entities
        rather than contractual clauses.
    """
    records = []

    for annotation in cuad_module.iter_annotations(cuad_json):
        clause_type = map_cuad_category(annotation["cuad_category"])
        if clause_type is None:
            continue  # Metadata category - deliberately excluded.

        records.append(
            {
                "contract_id": annotation["contract_id"],
                "clause_text": clean_clause_text(annotation["clause_text"]),
                "clause_type": clause_type,
                "original_label": annotation["cuad_category"],
                "source": cuad_module.CUAD_SOURCE,
                "is_synthetic": False,
                "answer_start": annotation["answer_start"],
                "licence": cuad_module.CUAD_LICENCE,
            }
        )

    return pd.DataFrame(records)


def build_synthetic_frame() -> pd.DataFrame:
    """Build the synthetic indemnification table.

    Returns:
        A DataFrame with the same columns as the real data, every row flagged
        ``is_synthetic=True``.
    """
    records = [
        {
            "contract_id": contract_id,
            "clause_text": clean_clause_text(clause_text),
            "clause_type": INDEMNIFICATION,
            "original_label": original_label,
            "source": SYNTHETIC_SOURCE,
            "is_synthetic": True,
            "answer_start": -1,  # Not applicable: there is no source document.
            "licence": "Project-authored, fictional",
        }
        for contract_id, clause_text, original_label in build_synthetic_indemnification()
    ]
    return pd.DataFrame(records)


def build_dataset(
    cuad_json_path: Path,
    train_fraction: float = 0.70,
    val_fraction: float = 0.15,
    seed: int = 42,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """Run the whole pipeline and return the processed dataset.

    Args:
        cuad_json_path: Path to the downloaded ``CUAD_v1.json``.
        train_fraction: Target training share (by clause count).
        val_fraction: Target validation share (by clause count).
        seed: Seed controlling the reproducible contract shuffle.

    Returns:
        A ``(dataframe, report)`` tuple. ``report`` records the raw dataset
        facts and how many rows each cleaning step removed, so the build is
        fully auditable.
    """
    print(f"[build] Loading {cuad_json_path}")
    cuad_json = cuad_module.load_cuad(cuad_json_path)
    raw_counts = cuad_module.count_questions(cuad_json)
    print(f"[build] Raw CUAD: {raw_counts}")

    # --- 1-3. Extract, map and clean -------------------------------------
    real = extract_real_clauses(cuad_json)
    after_mapping = len(real)
    print(f"[build] Real clauses after mapping/metadata removal: {after_mapping:,}")

    # --- 4. Drop empties and fragments ------------------------------------
    real = drop_short_and_empty(real)
    after_length_filter = len(real)
    print(f"[build] After dropping empty/short records: {after_length_filter:,}")

    # --- 5. Add the synthetic indemnification examples ---------------------
    synthetic = build_synthetic_frame()
    synthetic = drop_short_and_empty(synthetic)
    print(f"[build] Synthetic indemnification clauses: {len(synthetic):,}")

    # Real data is concatenated first so that, if a synthetic clause ever
    # duplicated a real one, the REAL record is the copy that is kept.
    combined = pd.concat([real, synthetic], ignore_index=True)

    # --- 6. Remove duplicates ---------------------------------------------
    before_dedup = len(combined)
    combined = deduplicate(combined)
    duplicates_removed = before_dedup - len(combined)
    print(f"[build] Duplicate clause texts removed: {duplicates_removed:,}")

    # --- 7-8. Missing values and identifiers -------------------------------
    combined = handle_missing_values(combined)
    combined = assign_clause_ids(combined)

    # --- 9. Split real and synthetic separately ---------------------------
    # Keeping them apart guarantees the real validation and test sets contain
    # no synthetic text, so scores on real contracts cannot be inflated.
    real_part = combined[~combined["is_synthetic"]].copy()
    synthetic_part = combined[combined["is_synthetic"]].copy()

    real_part = split_by_contract(real_part, train_fraction, val_fraction, seed)
    synthetic_part = split_by_contract(synthetic_part, train_fraction, val_fraction, seed)

    combined = pd.concat([real_part, synthetic_part], ignore_index=True)
    combined = order_columns(combined, extra=EXTRA_COLUMNS)

    # --- 10. Validate ------------------------------------------------------
    validation = validate_dataset(combined)
    leakage = check_no_leakage(combined)
    print(f"[build] Validation passed: {validation}")
    print(f"[build] Leakage check passed: {leakage}")

    report = {
        "raw_cuad": raw_counts,
        "real_clauses_after_mapping": after_mapping,
        "real_clauses_after_length_filter": after_length_filter,
        "real_dropped_as_short_or_empty": after_mapping - after_length_filter,
        "synthetic_clauses": int(len(synthetic)),
        "duplicates_removed": duplicates_removed,
        "final_rows": int(len(combined)),
        "validation": validation,
        "leakage_check": leakage,
    }
    return combined, report
