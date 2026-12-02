"""Command-line entry point that builds the LegalGuard AI clause dataset.

Usage (from the project root, with the virtual environment active)::

    python scripts/prepare_dataset.py --download     # download + build
    python scripts/prepare_dataset.py                # build (already downloaded)
    python scripts/prepare_dataset.py --no-figures   # skip the charts

Outputs
-------
``data/processed/clauses.csv``
    Every processed clause, real and synthetic, with a ``split`` column.
``data/processed/train.csv`` / ``val.csv`` / ``test.csv``
    **Real CUAD clauses only** - the primary evaluation sets.
``data/processed/synthetic_indemnification.csv``
    The synthetic examples, kept separate on purpose.
``data/samples/dataset_preview.csv``
    A 20-row preview, small enough to commit to Git.
``docs/dataset_statistics.json`` and ``docs/figures/*.png``
    Real statistics and charts for the report and the presentation.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List

# Make the project root importable when the script is run directly.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd  # noqa: E402

from legalguard.dataset import eda  # noqa: E402
from legalguard.dataset.build import build_dataset  # noqa: E402
from legalguard.dataset.cuad import download_cuad  # noqa: E402
from legalguard.dataset.splits import split_summary  # noqa: E402

RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
SAMPLES_DIR = PROJECT_ROOT / "data" / "samples"
DOCS_DIR = PROJECT_ROOT / "docs"
FIGURES_DIR = DOCS_DIR / "figures"

CUAD_JSON = RAW_DIR / "CUAD_v1.json"
PREVIEW_ROWS = 20


def parse_arguments(argv: List[str] | None = None) -> argparse.Namespace:
    """Define and parse the command-line options."""
    parser = argparse.ArgumentParser(
        description="Build the LegalGuard AI clause dataset from CUAD v1.",
    )
    parser.add_argument(
        "--download",
        action="store_true",
        help="Download CUAD_v1.json (~40 MB) before building.",
    )
    parser.add_argument(
        "--force-download",
        action="store_true",
        help="Re-download even if the raw file already exists.",
    )
    parser.add_argument(
        "--no-figures",
        action="store_true",
        help="Skip chart generation (useful on a machine without matplotlib).",
    )
    parser.add_argument(
        "--seed", type=int, default=42,
        help="Random seed for the reproducible contract shuffle (default: 42).",
    )
    parser.add_argument(
        "--train-fraction", type=float, default=0.70,
        help="Target training share by clause count (default: 0.70).",
    )
    parser.add_argument(
        "--val-fraction", type=float, default=0.15,
        help="Target validation share by clause count (default: 0.15).",
    )
    return parser.parse_args(argv)


def write_outputs(frame: pd.DataFrame) -> None:
    """Write every CSV output file."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)

    # Everything together, for inspection and for the EDA.
    frame.to_csv(PROCESSED_DIR / "clauses.csv", index=False, encoding="utf-8")
    print(f"[write] clauses.csv ({len(frame):,} rows)")

    # The primary splits contain REAL data only. Synthetic examples are kept
    # out so that any score reported on these files is a score on real
    # contracts, not on text we wrote ourselves.
    real = frame[~frame["is_synthetic"]]
    for split_name in ("train", "val", "test"):
        subset = real[real["split"] == split_name]
        subset.to_csv(PROCESSED_DIR / f"{split_name}.csv", index=False, encoding="utf-8")
        print(f"[write] {split_name}.csv ({len(subset):,} real rows)")

    synthetic = frame[frame["is_synthetic"]]
    synthetic.to_csv(
        PROCESSED_DIR / "synthetic_indemnification.csv", index=False, encoding="utf-8"
    )
    print(f"[write] synthetic_indemnification.csv ({len(synthetic):,} rows)")

    # A small, Git-friendly preview so the repository documents its own format.
    # Take an equal number of rows per category so the preview is representative.
    categories = sorted(frame["clause_type"].unique())
    per_category = max(1, PREVIEW_ROWS // len(categories))
    preview = pd.concat(
        [frame[frame["clause_type"] == category].head(per_category)
         for category in categories],
        ignore_index=True,
    )
    preview.to_csv(SAMPLES_DIR / "dataset_preview.csv", index=False, encoding="utf-8")
    print(f"[write] dataset_preview.csv ({len(preview)} rows)")


def main(argv: List[str] | None = None) -> int:
    """Run the dataset preparation pipeline. Returns a process exit code."""
    args = parse_arguments(argv)

    if args.download or args.force_download:
        download_cuad(CUAD_JSON, force=args.force_download)

    if not CUAD_JSON.exists():
        print(
            f"ERROR: {CUAD_JSON} not found.\n"
            "Run: python scripts/prepare_dataset.py --download",
            file=sys.stderr,
        )
        return 1

    frame, report = build_dataset(
        CUAD_JSON,
        train_fraction=args.train_fraction,
        val_fraction=args.val_fraction,
        seed=args.seed,
    )

    write_outputs(frame)

    # --- Statistics and figures -------------------------------------------
    statistics = eda.compute_statistics(frame, report["raw_cuad"])
    statistics["build_report"] = report
    eda.save_statistics(statistics, DOCS_DIR / "dataset_statistics.json")

    summary = split_summary(frame)
    summary.to_csv(DOCS_DIR / "split_summary.csv", index=False, encoding="utf-8")

    if not args.no_figures:
        eda.generate_all_figures(frame, FIGURES_DIR)

    # --- Console summary ---------------------------------------------------
    print("\n" + "=" * 68)
    print("DATASET SUMMARY")
    print("=" * 68)
    print(f"Contracts (real CUAD)   : {statistics['processed']['real_contracts']:,}")
    print(f"Total clauses           : {statistics['processed']['total_clauses']:,}")
    print(f"  real                  : {statistics['processed']['real_clauses']:,}")
    print(f"  synthetic             : {statistics['processed']['synthetic_clauses']:,}")
    print("\nClass distribution:")
    for label, count in statistics["class_distribution"].items():
        percent = statistics["class_distribution_percent"][label]
        print(f"  {label:<18} {count:>7,}  ({percent:>5.2f} %)")
    print("\nSplit distribution:")
    print(summary.to_string(index=False))
    print("=" * 68)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
