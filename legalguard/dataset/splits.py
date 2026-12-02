"""Train / validation / test splitting, grouped by contract.

Why not a plain random split?
-----------------------------
A single contract contributes many clauses, and clauses inside one contract
share drafting style, defined terms and party names. If clauses from the same
contract landed in both the training and the test set, a model could score well
simply by recognising that contract - not by understanding clause types. The
reported score would be optimistic and wrong.

This is called **group leakage**. The fix is to split by ``contract_id``: a
contract goes entirely into one split, never across two.

:func:`check_no_leakage` then verifies the result instead of assuming it.
"""

from __future__ import annotations

import random
from typing import Dict, List

import pandas as pd

from legalguard.dataset.preprocessing import normalise_for_comparison

#: Names of the three splits.
SPLIT_NAMES = ("train", "val", "test")


def split_by_contract(
    frame: pd.DataFrame,
    train_fraction: float = 0.70,
    val_fraction: float = 0.15,
    seed: int = 42,
) -> pd.DataFrame:
    """Assign every row to ``train``, ``val`` or ``test`` by contract.

    Contracts are shuffled with a fixed seed (so the split is reproducible),
    then filled into the training set until it reaches its target share of
    *clauses*, then into validation, with the remainder going to test.

    Target shares are measured in clauses rather than contracts because
    contracts differ greatly in length.

    Args:
        frame: Dataset containing a ``contract_id`` column.
        train_fraction: Target share of clauses for training.
        val_fraction: Target share of clauses for validation.
        seed: Random seed controlling the contract shuffle.

    Returns:
        A copy of ``frame`` with an added ``split`` column.

    Raises:
        ValueError: If the fractions do not leave a positive test share.
    """
    if not 0 < train_fraction < 1 or not 0 < val_fraction < 1:
        raise ValueError("Fractions must be between 0 and 1.")
    if train_fraction + val_fraction >= 1:
        raise ValueError("train_fraction + val_fraction must leave room for test.")

    working = frame.copy()

    # Number of clauses per contract, so we can fill by clause count.
    sizes = working.groupby("contract_id").size().to_dict()
    contract_ids: List[str] = sorted(sizes)  # sort first => deterministic
    random.Random(seed).shuffle(contract_ids)

    total = len(working)
    train_target = total * train_fraction
    val_target = total * val_fraction

    assignment: Dict[str, str] = {}
    train_count = 0
    val_count = 0

    for contract_id in contract_ids:
        size = sizes[contract_id]
        if train_count < train_target:
            assignment[contract_id] = "train"
            train_count += size
        elif val_count < val_target:
            assignment[contract_id] = "val"
            val_count += size
        else:
            assignment[contract_id] = "test"

    working["split"] = working["contract_id"].map(assignment)
    return working


def check_no_leakage(frame: pd.DataFrame) -> Dict[str, object]:
    """Verify that no contract and no clause text appears in two splits.

    Args:
        frame: Dataset containing ``contract_id``, ``clause_text`` and
            ``split`` columns.

    Returns:
        A dictionary describing the check result.

    Raises:
        ValueError: If a contract or an identical clause text is found in more
            than one split.
    """
    problems: List[str] = []

    # 1. A contract must belong to exactly one split.
    splits_per_contract = frame.groupby("contract_id")["split"].nunique()
    shared_contracts = splits_per_contract[splits_per_contract > 1]
    if len(shared_contracts):
        problems.append(
            f"{len(shared_contracts)} contract(s) appear in more than one split: "
            f"{list(shared_contracts.index[:5])}"
        )

    # 2. The same clause text must not appear in two splits.
    working = frame.copy()
    working["_key"] = working["clause_text"].map(normalise_for_comparison)
    splits_per_text = working.groupby("_key")["split"].nunique()
    shared_texts = splits_per_text[splits_per_text > 1]
    if len(shared_texts):
        problems.append(f"{len(shared_texts)} clause text(s) appear in more than one split")

    if problems:
        raise ValueError("Leakage check failed: " + "; ".join(problems))

    return {
        "contracts_in_multiple_splits": 0,
        "texts_in_multiple_splits": 0,
        "checked_rows": int(len(frame)),
        "checked_contracts": int(frame["contract_id"].nunique()),
    }


def split_summary(frame: pd.DataFrame) -> pd.DataFrame:
    """Build a readable table of how the data landed in each split.

    Args:
        frame: Dataset containing ``split``, ``contract_id`` and ``clause_type``.

    Returns:
        One row per split with clause counts, contract counts, the achieved
        percentage, and a column per clause type.
    """
    rows = []
    total = len(frame)

    for split_name in SPLIT_NAMES:
        subset = frame[frame["split"] == split_name]
        row = {
            "split": split_name,
            "clauses": int(len(subset)),
            "contracts": int(subset["contract_id"].nunique()),
            "percent": round(100 * len(subset) / total, 1) if total else 0.0,
        }
        counts = subset["clause_type"].value_counts().to_dict()
        for clause_type in sorted(frame["clause_type"].unique()):
            row[clause_type] = int(counts.get(clause_type, 0))
        rows.append(row)

    return pd.DataFrame(rows)
