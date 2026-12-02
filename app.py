"""Streamlit user interface for LegalGuard AI.

Run with:  python -m streamlit run app.py

This file deliberately contains presentation logic only. All analysis lives in
the :mod:`legalguard` package, which keeps the UI easy to change and the core
logic easy to test.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

import pandas as pd
import streamlit as st

from legalguard import __version__
from legalguard.auditor import audit
from legalguard.config import PLAYBOOK, RISK_LEVELS, SAMPLE_CONTRACT
from legalguard.extraction import extract_pages

# --------------------------------------------------------------------------
# Page setup
# --------------------------------------------------------------------------
st.set_page_config(page_title="LegalGuard AI", page_icon="⚖️", layout="wide")

st.title("⚖️ LegalGuard AI")
st.subheader("Contract clause & risk auditor")
st.caption(f"Educational prototype v{__version__} | English-language commercial contracts")
st.info(
    "Flags deviations from an illustrative playbook, not legal violations. "
    "Use fictional or public documents only; verify every result manually."
)

with st.sidebar:
    st.header("Example review playbook")
    for clause_type, rule in PLAYBOOK.items():
        st.markdown(f"**{clause_type}**")
        st.write(rule)
    st.caption(
        "Similarity is a text-matching score, not a calibrated confidence "
        "or risk probability."
    )


# --------------------------------------------------------------------------
# Document selection
# --------------------------------------------------------------------------
def load_document() -> Optional[Tuple[bytes, str]]:
    """Return the ``(bytes, filename)`` of the contract the user chose.

    Returns ``None`` when nothing has been selected yet, so the caller can stop.
    """
    uploaded = st.file_uploader(
        "Upload a text-based PDF or UTF-8 text contract", type=["pdf", "txt"]
    )
    use_demo = st.checkbox(
        "Use the fictional sample contract", value=uploaded is None
    )

    if use_demo:
        return SAMPLE_CONTRACT.read_bytes(), SAMPLE_CONTRACT.name
    if uploaded is not None:
        return uploaded.getvalue(), uploaded.name
    return None


document = load_document()
if document is None:
    st.stop()

data, filename = document


# --------------------------------------------------------------------------
# Analysis
# --------------------------------------------------------------------------
if st.button("Analyze contract", type="primary"):
    try:
        pages = extract_pages(data, filename)
        empty_pages: List[str] = [
            str(number) for number, text in pages if not text.strip()
        ]
        findings = audit(pages)
    except Exception as exc:  # Surface the problem instead of a stack trace.
        st.error(f"Could not process the document: {exc}")
        st.stop()

    if empty_pages:
        st.warning(
            "No extractable text on page(s): "
            + ", ".join(empty_pages)
            + ". OCR is not implemented."
        )

    if not findings:
        st.warning("No usable text blocks found. No risk conclusion can be drawn.")
        st.stop()

    df = pd.DataFrame(findings)
    counts = df["Risk"].value_counts().reindex(RISK_LEVELS, fill_value=0)

    # --- Summary metrics ---
    col_a, col_b, col_c, col_d = st.columns(4)
    col_a.metric("Text blocks", len(df))
    col_b.metric("High risk", int(counts["High"]))
    col_c.metric("Needs review", int(counts["Review"]))
    col_d.metric("Low risk flags", int(counts["Low"]))

    st.bar_chart(counts.rename("Count"))

    # --- Coverage warning ---
    missing = set(PLAYBOOK) - set(df["Clause type"])
    if missing:
        st.warning(
            "Target clauses not detected: "
            + ", ".join(sorted(missing))
            + ". This does not prove they are absent."
        )

    # --- Detailed findings ---
    st.subheader("Evidence and risk findings")
    # width="stretch" replaces the deprecated use_container_width=True (Streamlit 1.49+).
    st.dataframe(df, hide_index=True, width="stretch")

    for finding in findings:
        header = (
            f"{finding['Risk']} | {finding['Clause type']} | Page {finding['Page']}"
        )
        with st.expander(header):
            st.write(finding["Original text"])
            st.write("Finding: " + finding["Reason"])
            st.write("Playbook: " + finding["Playbook"])

    st.caption(
        "Low flags do not establish that a contract is safe. The prototype may "
        "miss clauses or exceptions, especially across pages."
    )
