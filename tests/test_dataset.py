"""Tests for the Phase 2 dataset preparation pipeline.

Two kinds of test live here:

* **Unit tests** run on small hand-made inputs and always execute.
* **Integration tests** run against the real processed CSV files and are
  skipped automatically when the dataset has not been built yet, so the suite
  still passes on a fresh clone.

Run with:  python -m pytest -v
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from legalguard.dataset.build import build_synthetic_frame, extract_real_clauses
from legalguard.dataset.cuad import count_questions, iter_annotations, list_categories
from legalguard.dataset.mapping import (
    LIABILITY_CATEGORIES,
    METADATA_CATEGORIES,
    TARGET_CATEGORIES,
    TERMINATION_CATEGORIES,
    map_cuad_category,
)
from legalguard.dataset.preprocessing import (
    REQUIRED_COLUMNS,
    clean_clause_text,
    deduplicate,
    drop_short_and_empty,
    handle_missing_values,
    normalise_for_comparison,
    validate_dataset,
    word_count,
)
from legalguard.dataset.splits import check_no_leakage, split_by_contract, split_summary
from legalguard.dataset.synthetic import (
    INDEMNIFICATION_CLAUSES,
    build_synthetic_indemnification,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RAW_CUAD = PROJECT_ROOT / "data" / "raw" / "CUAD_v1.json"


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def make_frame(rows: list[dict]) -> pd.DataFrame:
    """Build a small dataset frame with sensible defaults for missing keys."""
    defaults = {
        "clause_id": "CL000001",
        "contract_id": "C1",
        "clause_text": "Either party may terminate this agreement with notice.",
        "clause_type": "Termination",
        "original_label": "Termination For Convenience",
        "source": "CUAD_v1",
        "is_synthetic": False,
    }
    return pd.DataFrame([{**defaults, **row} for row in rows])


FAKE_CUAD = {
    "version": "test",
    "data": [
        {
            "title": "FAKE_CONTRACT_1",
            "paragraphs": [
                {
                    "context": "full contract text",
                    "qas": [
                        {
                            "id": "FAKE_CONTRACT_1__Cap On Liability",
                            "question": "...",
                            "is_impossible": False,
                            "answers": [
                                {"text": "Total liability shall not exceed $500,000.",
                                 "answer_start": 10}
                            ],
                        },
                        {
                            "id": "FAKE_CONTRACT_1__Parties",
                            "question": "...",
                            "is_impossible": False,
                            "answers": [{"text": "ACME Corporation", "answer_start": 0}],
                        },
                        {
                            "id": "FAKE_CONTRACT_1__Non-Compete",
                            "question": "...",
                            "is_impossible": True,
                            "answers": [],
                        },
                    ],
                }
            ],
        }
    ],
}


# --------------------------------------------------------------------------
# Text cleaning - must preserve meaning
# --------------------------------------------------------------------------
def test_cleaning_collapses_whitespace_and_newlines() -> None:
    assert clean_clause_text("Liability  shall\n not   exceed\t$1,000,000.") == (
        "Liability shall not exceed $1,000,000."
    )


def test_cleaning_preserves_monetary_amounts() -> None:
    """Currency symbols, separators and decimals must survive cleaning."""
    text = clean_clause_text("The cap is $1,000,000.50 or 25% of fees.")
    assert "$1,000,000.50" in text
    assert "25%" in text


def test_cleaning_preserves_negation() -> None:
    """Negation reverses legal meaning and must never be stripped."""
    text = clean_clause_text("The Supplier shall not be liable and no cap applies.")
    assert "not" in text.split()
    assert "no" in text.split()


def test_cleaning_preserves_notice_periods() -> None:
    assert "30 days" in clean_clause_text("Terminate on 30 days written notice.")


def test_cleaning_preserves_legal_terminology() -> None:
    """Words that differ only by suffix must not be merged or stemmed."""
    text = clean_clause_text("The indemnification and indemnified party shall indemnify.")
    for term in ("indemnification", "indemnified", "indemnify"):
        assert term in text


def test_cleaning_removes_page_markers_and_filler() -> None:
    cleaned = clean_clause_text("Clause text <PAGE> continues ------- here.")
    assert "<PAGE>" not in cleaned
    assert "-------" not in cleaned
    assert "Clause text continues here." == cleaned


def test_cleaning_handles_non_string_input() -> None:
    assert clean_clause_text(None) == ""  # type: ignore[arg-type]


def test_normalise_for_comparison_ignores_formatting() -> None:
    a = normalise_for_comparison("The Supplier SHALL pay.")
    b = normalise_for_comparison("the supplier   shall pay!!")
    assert a == b


# --------------------------------------------------------------------------
# Category mapping
# --------------------------------------------------------------------------
@pytest.mark.parametrize("category", sorted(TERMINATION_CATEGORIES))
def test_termination_categories_map_to_termination(category: str) -> None:
    assert map_cuad_category(category) == "Termination"


@pytest.mark.parametrize("category", sorted(LIABILITY_CATEGORIES))
def test_liability_categories_map_to_liability(category: str) -> None:
    assert map_cuad_category(category) == "Liability"


@pytest.mark.parametrize("category", sorted(METADATA_CATEGORIES))
def test_metadata_categories_are_dropped(category: str) -> None:
    assert map_cuad_category(category) is None


def test_unrelated_categories_map_to_other() -> None:
    assert map_cuad_category("Governing Law") == "Other"
    assert map_cuad_category("License Grant") == "Other"


def test_mapping_never_invents_indemnification() -> None:
    """CUAD has no indemnification annotations, so the mapper must never
    produce that label from a CUAD category."""
    candidates = (
        sorted(TERMINATION_CATEGORIES)
        + sorted(LIABILITY_CATEGORIES)
        + sorted(METADATA_CATEGORIES)
        + ["Governing Law", "Insurance", "Covenant Not To Sue", "Audit Rights"]
    )
    assert all(map_cuad_category(c) != "Indemnification" for c in candidates)


def test_mapping_output_is_always_a_valid_label() -> None:
    result = map_cuad_category("Some Unknown Future Category")
    assert result in TARGET_CATEGORIES


# --------------------------------------------------------------------------
# CUAD parsing
# --------------------------------------------------------------------------
def test_iter_annotations_extracts_answer_spans() -> None:
    annotations = list(iter_annotations(FAKE_CUAD))
    # Two answered questions; the is_impossible one yields nothing.
    assert len(annotations) == 2
    first = annotations[0]
    assert first["contract_id"] == "FAKE_CONTRACT_1"
    assert first["cuad_category"] == "Cap On Liability"
    assert first["answer_start"] == 10


def test_count_questions_reports_raw_facts() -> None:
    counts = count_questions(FAKE_CUAD)
    assert counts == {
        "contracts": 1,
        "questions": 3,
        "unanswered_questions": 1,
        "answer_spans": 2,
    }


def test_list_categories_is_sorted_and_unique() -> None:
    assert list_categories(FAKE_CUAD) == ["Cap On Liability", "Non-Compete", "Parties"]


def test_extract_real_clauses_drops_metadata_and_keeps_source() -> None:
    frame = extract_real_clauses(FAKE_CUAD)
    # "Parties" is metadata and must be excluded.
    assert list(frame["original_label"]) == ["Cap On Liability"]
    assert frame.iloc[0]["clause_type"] == "Liability"
    assert frame.iloc[0]["is_synthetic"] is False or frame.iloc[0]["is_synthetic"] == False
    assert frame.iloc[0]["source"] == "CUAD_v1"
    assert frame.iloc[0]["licence"] == "CC BY 4.0"


# --------------------------------------------------------------------------
# Filtering, deduplication, missing values
# --------------------------------------------------------------------------
def test_drop_short_and_empty_removes_fragments() -> None:
    frame = make_frame([
        {"clause_text": "Either party may terminate this agreement immediately."},
        {"clause_text": "Too short"},
        {"clause_text": "   "},
    ])
    assert len(drop_short_and_empty(frame)) == 1


def test_deduplicate_keeps_first_occurrence() -> None:
    frame = make_frame([
        {"contract_id": "C1", "clause_text": "The Supplier shall indemnify the Customer fully."},
        {"contract_id": "C2", "clause_text": "the supplier shall indemnify the customer fully"},
        {"contract_id": "C3", "clause_text": "A completely different clause about audit rights."},
    ])
    result = deduplicate(frame)
    assert len(result) == 2
    assert result.iloc[0]["contract_id"] == "C1"  # first copy survives


def test_handle_missing_values_fills_and_drops() -> None:
    frame = make_frame([
        {"source": None, "original_label": None},
        {"clause_text": None},
    ])
    result = handle_missing_values(frame)
    assert len(result) == 1  # the row without text is dropped
    assert result.iloc[0]["source"] == "unknown"
    assert result.iloc[0]["original_label"] == "unknown"


def test_word_count() -> None:
    assert word_count("one two three") == 3


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------
def test_validate_accepts_a_good_dataset() -> None:
    frame = make_frame([
        {"clause_id": "CL000001", "clause_text": "Either party may terminate with thirty days notice."},
        {"clause_id": "CL000002", "clause_text": "Total liability shall not exceed the fees paid."},
    ])
    report = validate_dataset(frame)
    assert report["rows"] == 2
    assert report["duplicate_texts"] == 0


def test_validate_rejects_missing_columns() -> None:
    frame = pd.DataFrame([{"clause_text": "x"}])
    with pytest.raises(ValueError, match="Missing required columns"):
        validate_dataset(frame)


def test_validate_rejects_duplicate_ids() -> None:
    frame = make_frame([
        {"clause_id": "CL000001", "clause_text": "Either party may terminate with thirty days notice."},
        {"clause_id": "CL000001", "clause_text": "Total liability shall not exceed the fees paid."},
    ])
    with pytest.raises(ValueError, match="duplicate clause_id"):
        validate_dataset(frame)


def test_validate_rejects_unknown_label() -> None:
    frame = make_frame([{"clause_type": "Confidentiality"}])
    with pytest.raises(ValueError, match="unexpected clause_type"):
        validate_dataset(frame)


def test_validate_rejects_empty_dataset() -> None:
    empty = pd.DataFrame(columns=REQUIRED_COLUMNS)
    with pytest.raises(ValueError, match="empty"):
        validate_dataset(empty)


# --------------------------------------------------------------------------
# Splitting and leakage
# --------------------------------------------------------------------------
def build_split_fixture() -> pd.DataFrame:
    """20 contracts of 10 clauses each, with unique text per clause."""
    rows = []
    for contract in range(20):
        for clause in range(10):
            rows.append({
                "clause_id": f"CL{contract:02d}{clause:02d}",
                "contract_id": f"CONTRACT_{contract:02d}",
                "clause_text": f"Clause number {clause} of contract {contract} with enough words.",
            })
    return make_frame(rows)


def test_split_assigns_every_row() -> None:
    result = split_by_contract(build_split_fixture())
    assert result["split"].isna().sum() == 0
    assert set(result["split"]) <= {"train", "val", "test"}


def test_split_never_puts_a_contract_in_two_splits() -> None:
    result = split_by_contract(build_split_fixture())
    assert (result.groupby("contract_id")["split"].nunique() == 1).all()


def test_split_proportions_are_approximately_correct() -> None:
    result = split_by_contract(build_split_fixture())
    train_share = (result["split"] == "train").mean()
    assert 0.60 <= train_share <= 0.80  # whole contracts => some wobble


def test_split_is_reproducible_with_the_same_seed() -> None:
    a = split_by_contract(build_split_fixture(), seed=7)
    b = split_by_contract(build_split_fixture(), seed=7)
    assert a["split"].tolist() == b["split"].tolist()


def test_split_rejects_impossible_fractions() -> None:
    with pytest.raises(ValueError):
        split_by_contract(build_split_fixture(), train_fraction=0.9, val_fraction=0.2)


def test_leakage_check_passes_on_a_clean_split() -> None:
    result = split_by_contract(build_split_fixture())
    assert check_no_leakage(result)["contracts_in_multiple_splits"] == 0


def test_leakage_check_detects_shared_contract() -> None:
    result = split_by_contract(build_split_fixture())
    # Force one contract to straddle two splits.
    first_contract = result.iloc[0]["contract_id"]
    mask = result["contract_id"] == first_contract
    result.loc[result[mask].index[0], "split"] = "train"
    result.loc[result[mask].index[1], "split"] = "test"
    with pytest.raises(ValueError, match="more than one split"):
        check_no_leakage(result)


def test_leakage_check_detects_duplicate_text_across_splits() -> None:
    frame = make_frame([
        {"clause_id": "A", "contract_id": "C1", "clause_text": "Identical boilerplate clause text here."},
        {"clause_id": "B", "contract_id": "C2", "clause_text": "Identical boilerplate clause text here."},
    ])
    frame["split"] = ["train", "test"]
    with pytest.raises(ValueError, match="Leakage check failed"):
        check_no_leakage(frame)


def test_split_summary_has_one_row_per_split() -> None:
    result = split_by_contract(build_split_fixture())
    summary = split_summary(result)
    assert list(summary["split"]) == ["train", "val", "test"]
    assert summary["clauses"].sum() == len(result)


# --------------------------------------------------------------------------
# Synthetic indemnification data
# --------------------------------------------------------------------------
def test_synthetic_clauses_are_unique() -> None:
    keys = [normalise_for_comparison(c) for c in INDEMNIFICATION_CLAUSES]
    assert len(set(keys)) == len(keys)


def test_synthetic_clauses_are_long_enough() -> None:
    assert all(word_count(c) >= 5 for c in INDEMNIFICATION_CLAUSES)


def test_synthetic_clauses_mention_indemnity() -> None:
    """Every synthetic example must actually be about indemnification.

    The stem "indemni" covers indemnify / indemnity / indemnification /
    indemnitee. "harmless" is accepted on its own because drafters routinely
    split the phrase, as in "hold the Customer harmless".
    """
    for clause in INDEMNIFICATION_CLAUSES:
        lowered = clause.lower()
        assert "indemni" in lowered or "harmless" in lowered, clause


def test_synthetic_records_are_grouped_into_contracts() -> None:
    records = build_synthetic_indemnification()
    assert len(records) == len(INDEMNIFICATION_CLAUSES)
    contract_ids = {contract_id for contract_id, _, _ in records}
    assert len(contract_ids) > 1
    assert all(cid.startswith("SYNTHETIC_CONTRACT_") for cid in contract_ids)


def test_synthetic_frame_is_flagged_correctly() -> None:
    frame = build_synthetic_frame()
    assert frame["is_synthetic"].all()
    assert (frame["clause_type"] == "Indemnification").all()
    assert (frame["source"] == "synthetic_handwritten").all()
    assert (frame["answer_start"] == -1).all()


# --------------------------------------------------------------------------
# Integration tests against the real built dataset (skipped if not built)
# --------------------------------------------------------------------------
needs_dataset = pytest.mark.skipif(
    not (PROCESSED_DIR / "clauses.csv").exists(),
    reason="Dataset not built. Run: python scripts/prepare_dataset.py --download",
)


@needs_dataset
def test_processed_dataset_passes_validation() -> None:
    frame = pd.read_csv(PROCESSED_DIR / "clauses.csv")
    report = validate_dataset(frame)
    assert report["rows"] > 1000


@needs_dataset
def test_processed_dataset_has_no_leakage() -> None:
    frame = pd.read_csv(PROCESSED_DIR / "clauses.csv")
    assert check_no_leakage(frame)["texts_in_multiple_splits"] == 0


@needs_dataset
def test_primary_splits_contain_no_synthetic_data() -> None:
    """Real evaluation sets must be free of text we wrote ourselves."""
    for name in ("train", "val", "test"):
        frame = pd.read_csv(PROCESSED_DIR / f"{name}.csv")
        assert not frame["is_synthetic"].any(), f"{name}.csv contains synthetic rows"


@needs_dataset
def test_all_indemnification_records_are_synthetic() -> None:
    """No real CUAD clause may ever carry the Indemnification label."""
    frame = pd.read_csv(PROCESSED_DIR / "clauses.csv")
    indemnification = frame[frame["clause_type"] == "Indemnification"]
    assert len(indemnification) > 0
    assert indemnification["is_synthetic"].all()


@needs_dataset
def test_required_columns_present_in_every_output() -> None:
    for name in ("clauses", "train", "val", "test", "synthetic_indemnification"):
        frame = pd.read_csv(PROCESSED_DIR / f"{name}.csv")
        assert set(REQUIRED_COLUMNS).issubset(frame.columns), name


@pytest.mark.skipif(not RAW_CUAD.exists(), reason="Raw CUAD file not downloaded")
def test_real_cuad_has_no_indemnification_category() -> None:
    """Documents the factual basis for using synthetic indemnification data."""
    import json

    with RAW_CUAD.open(encoding="utf-8") as handle:
        cuad = json.load(handle)
    categories = list_categories(cuad)
    assert len(categories) == 41
    assert not any("indemnif" in c.lower() for c in categories)
