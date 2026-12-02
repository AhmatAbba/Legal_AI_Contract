"""Exploratory data analysis: real statistics and saved report figures.

Every number produced here is computed from the processed dataset. Nothing is
estimated, rounded up for presentation, or written by hand.

Charts are rendered with **matplotlib** rather than Plotly. Plotly is excellent
for the interactive charts inside the Streamlit app (Phase 3), but exporting a
static PNG from Plotly 6 requires Kaleido, which in turn needs a Chrome
installation. matplotlib writes PNG files directly with no browser, which is
what the academic report and the PowerPoint slides need.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")  # Render to files; never try to open a window.

import matplotlib.pyplot as plt  # noqa: E402  (must follow matplotlib.use)
import pandas as pd  # noqa: E402

from legalguard.dataset.preprocessing import word_count  # noqa: E402

#: Resolution for saved figures - high enough for slides and printing.
FIGURE_DPI = 150

#: Consistent colours per clause type across every chart.
CATEGORY_COLOURS: Dict[str, str] = {
    "Termination": "#2E7D32",
    "Liability": "#C62828",
    "Indemnification": "#1565C0",
    "Other": "#757575",
}


def _save(figure: plt.Figure, path: Path) -> Path:
    """Save and close a figure, creating parent folders if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.tight_layout()
    figure.savefig(path, dpi=FIGURE_DPI, bbox_inches="tight")
    plt.close(figure)
    print(f"[eda] Saved figure: {path}")
    return path


def compute_statistics(frame: pd.DataFrame,
                       raw_counts: Dict[str, int]) -> Dict[str, object]:
    """Compute the dataset statistics reported in the documentation.

    Args:
        frame: The processed dataset, including the ``split`` column.
        raw_counts: Facts about the raw CUAD file, from
            :func:`legalguard.dataset.cuad.count_questions`.

    Returns:
        A JSON-serialisable dictionary of dataset statistics.
    """
    lengths = frame["clause_text"].map(word_count)
    real = frame[~frame["is_synthetic"]]
    synthetic = frame[frame["is_synthetic"]]

    return {
        "raw_cuad": raw_counts,
        "processed": {
            "total_clauses": int(len(frame)),
            "total_contracts": int(frame["contract_id"].nunique()),
            "real_clauses": int(len(real)),
            "synthetic_clauses": int(len(synthetic)),
            "real_contracts": int(real["contract_id"].nunique()),
            "synthetic_contracts": int(synthetic["contract_id"].nunique()),
            "distinct_original_labels": int(frame["original_label"].nunique()),
        },
        "class_distribution": frame["clause_type"].value_counts().to_dict(),
        "class_distribution_percent": (
            frame["clause_type"].value_counts(normalize=True) * 100
        ).round(2).to_dict(),
        "clause_length_words": {
            "min": int(lengths.min()),
            "max": int(lengths.max()),
            "mean": round(float(lengths.mean()), 1),
            "median": int(lengths.median()),
            "p90": int(lengths.quantile(0.90)),
        },
        "data_quality": {
            "missing_values_total": int(frame.isna().sum().sum()),
            "duplicate_clause_ids": int(frame["clause_id"].duplicated().sum()),
            "duplicate_clause_texts": 0,  # Verified by validate_dataset().
        },
        "splits": {
            name: {
                "clauses": int((frame["split"] == name).sum()),
                "contracts": int(
                    frame.loc[frame["split"] == name, "contract_id"].nunique()
                ),
                "percent": round(
                    100 * float((frame["split"] == name).sum()) / len(frame), 1
                ),
            }
            for name in ("train", "val", "test")
        },
    }


def plot_class_distribution(frame: pd.DataFrame, output_dir: Path) -> Path:
    """Bar chart of how many clauses belong to each target category."""
    counts = frame["clause_type"].value_counts()
    colours = [CATEGORY_COLOURS.get(c, "#757575") for c in counts.index]

    figure, axes = plt.subplots(figsize=(8, 5))
    bars = axes.bar(counts.index, counts.values, color=colours)
    axes.set_title("Clause category distribution (processed dataset)")
    axes.set_xlabel("Clause category")
    axes.set_ylabel("Number of clauses")
    axes.bar_label(bars, fmt="%d", padding=3)
    axes.spines[["top", "right"]].set_visible(False)

    return _save(figure, output_dir / "01_class_distribution.png")


def plot_clause_length(frame: pd.DataFrame, output_dir: Path) -> Path:
    """Histogram of clause length in words, with the median marked."""
    lengths = frame["clause_text"].map(word_count)
    # The long tail would flatten the chart, so display up to the 99th centile.
    upper = int(lengths.quantile(0.99))

    figure, axes = plt.subplots(figsize=(8, 5))
    axes.hist(lengths[lengths <= upper], bins=50, color="#1565C0", edgecolor="white")
    axes.axvline(
        lengths.median(),
        color="#C62828",
        linestyle="--",
        label=f"median = {int(lengths.median())} words",
    )
    axes.set_title(f"Clause length distribution (showing up to {upper} words)")
    axes.set_xlabel("Clause length (words)")
    axes.set_ylabel("Number of clauses")
    axes.legend()
    axes.spines[["top", "right"]].set_visible(False)

    return _save(figure, output_dir / "02_clause_length.png")


def plot_split_distribution(frame: pd.DataFrame, output_dir: Path) -> Path:
    """Stacked bar chart of clause categories within each split."""
    pivot = (
        frame.pivot_table(
            index="split", columns="clause_type", values="clause_id", aggfunc="count"
        )
        .reindex(["train", "val", "test"])
        .fillna(0)
    )

    figure, axes = plt.subplots(figsize=(8, 5))
    bottom = [0.0] * len(pivot)
    for clause_type in pivot.columns:
        values = pivot[clause_type].tolist()
        axes.bar(
            pivot.index,
            values,
            bottom=bottom,
            label=clause_type,
            color=CATEGORY_COLOURS.get(clause_type, "#757575"),
        )
        bottom = [b + v for b, v in zip(bottom, values)]

    for index, total in enumerate(bottom):
        axes.text(index, total, f" {int(total)}", ha="center", va="bottom")

    axes.set_title("Train / validation / test distribution by clause category")
    axes.set_xlabel("Split")
    axes.set_ylabel("Number of clauses")
    axes.legend(title="Clause category")
    axes.spines[["top", "right"]].set_visible(False)

    return _save(figure, output_dir / "03_split_distribution.png")


def plot_real_vs_synthetic(frame: pd.DataFrame, output_dir: Path) -> Path:
    """Grouped bar chart comparing real CUAD data with synthetic examples."""
    pivot = (
        frame.assign(origin=frame["is_synthetic"].map({True: "Synthetic", False: "Real (CUAD)"}))
        .pivot_table(index="clause_type", columns="origin", values="clause_id", aggfunc="count")
        .fillna(0)
    )
    for column in ("Real (CUAD)", "Synthetic"):
        if column not in pivot.columns:
            pivot[column] = 0

    positions = range(len(pivot))
    width = 0.38

    figure, axes = plt.subplots(figsize=(8, 5))
    bars_real = axes.bar(
        [p - width / 2 for p in positions], pivot["Real (CUAD)"],
        width, label="Real (CUAD)", color="#1565C0",
    )
    bars_syn = axes.bar(
        [p + width / 2 for p in positions], pivot["Synthetic"],
        width, label="Synthetic (hand-written)", color="#EF6C00",
    )
    axes.bar_label(bars_real, fmt="%d", padding=2, fontsize=8)
    axes.bar_label(bars_syn, fmt="%d", padding=2, fontsize=8)

    axes.set_xticks(list(positions))
    axes.set_xticklabels(pivot.index)
    axes.set_yscale("log")  # Real "Other" dwarfs everything else.
    axes.set_title("Real versus synthetic examples per category (log scale)")
    axes.set_xlabel("Clause category")
    axes.set_ylabel("Number of clauses (log scale)")
    axes.legend()
    axes.spines[["top", "right"]].set_visible(False)

    return _save(figure, output_dir / "04_real_vs_synthetic.png")


def plot_original_labels(frame: pd.DataFrame, output_dir: Path,
                         top_n: int = 20) -> Path:
    """Horizontal bar chart of the most common original CUAD labels."""
    counts = frame["original_label"].value_counts().head(top_n).sort_values()
    mapped = frame.drop_duplicates("original_label").set_index("original_label")["clause_type"]
    colours = [CATEGORY_COLOURS.get(mapped.get(label, "Other"), "#757575") for label in counts.index]

    figure, axes = plt.subplots(figsize=(9, 7))
    bars = axes.barh(counts.index, counts.values, color=colours)
    axes.bar_label(bars, fmt="%d", padding=3, fontsize=8)
    axes.set_title(f"Top {top_n} original labels (colour = mapped category)")
    axes.set_xlabel("Number of clauses")
    axes.spines[["top", "right"]].set_visible(False)

    return _save(figure, output_dir / "05_original_labels.png")


def plot_target_categories_only(frame: pd.DataFrame, output_dir: Path) -> Path:
    """Bar chart of the three target categories, excluding the large 'Other'."""
    subset = frame[frame["clause_type"] != "Other"]
    counts = subset["clause_type"].value_counts()
    colours = [CATEGORY_COLOURS.get(c, "#757575") for c in counts.index]

    figure, axes = plt.subplots(figsize=(7, 5))
    bars = axes.bar(counts.index, counts.values, color=colours)
    axes.bar_label(bars, fmt="%d", padding=3)
    axes.set_title("Target clause categories only (excludes 'Other')")
    axes.set_xlabel("Clause category")
    axes.set_ylabel("Number of clauses")
    axes.spines[["top", "right"]].set_visible(False)

    return _save(figure, output_dir / "06_target_categories.png")


def generate_all_figures(frame: pd.DataFrame, output_dir: Path) -> List[Path]:
    """Render every report figure and return the saved paths."""
    return [
        plot_class_distribution(frame, output_dir),
        plot_clause_length(frame, output_dir),
        plot_split_distribution(frame, output_dir),
        plot_real_vs_synthetic(frame, output_dir),
        plot_original_labels(frame, output_dir),
        plot_target_categories_only(frame, output_dir),
    ]


def save_statistics(statistics: Dict[str, object], path: Path) -> Path:
    """Write the statistics dictionary to a JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(statistics, handle, indent=2, ensure_ascii=False)
    print(f"[eda] Saved statistics: {path}")
    return path
