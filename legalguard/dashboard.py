"""Presentation helpers; no Streamlit dependency for unit testing."""
from __future__ import annotations
import pandas as pd

RISKS = ("High", "Review", "Low", "Not assessed")
TARGETS = ("Termination", "Liability", "Indemnification")


def matching_types(row):
    """Keep linguistic candidates distinct from the model's category."""
    types = {str(row.get("Clause type", ""))}
    types.update(t.strip() for t in str(row.get("Candidate types", "")).split(",") if t.strip())
    if row.get("Indemnification candidate", False):
        types.add("Indemnification")
    return types


def target_counts(df):
    return {kind: sum(kind in matching_types(row) for row in df.to_dict("records")) for kind in TARGETS}


def filter_findings(df, risks, categories, search=""):
    search = search.strip().casefold()
    def matches(row):
        if row["Risk"] not in risks or not matching_types(row).intersection(categories):
            return False
        return not search or search in " ".join(str(row.get(k, "")) for k in (
            "Original text", "Section", "Rule IDs", "Reason", "Clause ID", "Rule evidence")).casefold()
    mask = [matches(row) for row in df.to_dict("records")]
    return df.loc[mask].copy()


def safe_csv(df):
    """Prefix potentially executable spreadsheet cells with an apostrophe."""
    safe = df.apply(lambda col: col.map(lambda v: "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v))
    return safe.to_csv(index=False).encode("utf-8-sig")
