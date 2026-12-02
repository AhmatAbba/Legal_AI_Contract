"""Streamlit user interface for LegalGuard AI.

Run with:  python -m streamlit run app.py

This file contains presentation logic only. Document extraction lives in
:mod:`legalguard.documents` and the analysis in :mod:`legalguard.auditor`,
which keeps the interface easy to change and the core logic easy to test.

Privacy: uploaded contracts are held in memory for the duration of the
request only. Nothing is written to disk and nothing is sent to any external
service.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

import pandas as pd
import streamlit as st

from legalguard import __version__
from legalguard.auditor import audit_document
from legalguard.config import (
    MAX_UPLOAD_MB,
    PLAYBOOK,
    RISK_LEVELS,
    SAMPLE_CONTRACT,
    SUPPORTED_FORMATS,
)
from legalguard.documents import (
    DocumentExtractionError,
    DocumentValidationError,
    ExtractedDocument,
    process_document,
)
from legalguard.documents.validation import max_upload_bytes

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

    st.divider()
    st.header("Upload rules")
    st.write("Accepted formats: " + ", ".join(f"`.{f}`" for f in SUPPORTED_FORMATS))
    st.write(f"Maximum size: {max_upload_bytes() // 1024 // 1024} MB")
    st.caption(
        "Documents are processed in memory only. Nothing is stored on disk "
        "and nothing is sent to an external service."
    )


# --------------------------------------------------------------------------
# Document selection
# --------------------------------------------------------------------------
def load_document() -> Optional[Tuple[bytes, str]]:
    """Return the ``(bytes, filename)`` of the contract the user chose.

    Returns ``None`` when nothing has been selected yet, so the caller can stop.
    """
    uploaded = st.file_uploader(
        f"Upload a contract ({', '.join('.' + f for f in SUPPORTED_FORMATS)})",
        type=list(SUPPORTED_FORMATS),
        help=f"Text-based documents only. Maximum {MAX_UPLOAD_MB} MB. "
             "Scanned PDFs cannot be read because OCR is not implemented.",
    )
    use_demo = st.checkbox("Use the fictional sample contract", value=uploaded is None)

    if use_demo:
        return SAMPLE_CONTRACT.read_bytes(), SAMPLE_CONTRACT.name
    if uploaded is not None:
        return uploaded.getvalue(), uploaded.name
    return None


def show_document_information(document: ExtractedDocument) -> None:
    """Display the extraction summary and any warnings."""
    st.subheader("Document information")

    summary = document.summary()
    col_a, col_b, col_c, col_d = st.columns(4)
    col_a.metric("Format", summary["Format"])
    col_b.metric("Pages", summary["Pages"])
    col_c.metric("Words", f"{summary['Words']:,}")
    col_d.metric("Clauses extracted", summary["Clauses extracted"])

    details = {
        "Characters": f"{summary['Characters']:,}",
        "Clauses crossing a page break": summary["Clauses crossing pages"],
        "Pages without a text layer": summary["Pages without text layer"],
    }
    st.caption(" · ".join(f"{key}: {value}" for key, value in details.items()))

    if document.page_count is None:
        st.caption(
            "ℹ️ This format does not record page boundaries, so page "
            "references show as 'n/a'. Page numbers are never invented."
        )

    for warning in document.warnings:
        st.warning(warning)


def show_text_preview(document: ExtractedDocument) -> None:
    """Show the beginning of the extracted text so the user can sanity-check it."""
    with st.expander("Extracted text preview (first 3,000 characters)"):
        preview = document.full_text[:3000]
        if len(document.full_text) > 3000:
            preview += "\n\n[... truncated ...]"
        st.text(preview or "(no text extracted)")


def show_clause_preview(document: ExtractedDocument) -> None:
    """Show the segmented clauses with their source references."""
    with st.expander(f"Clause preview table ({document.clause_count} clauses)"):
        rows = [
            {
                "Clause ID": clause.clause_id,
                "Page": clause.page_label,
                "Section": clause.heading,
                "Words": clause.word_count,
                "Text": clause.normalized_text,
                "Warnings": " ".join(clause.extraction_warnings),
            }
            for clause in document.clauses
        ]
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        else:
            st.write("No clauses were extracted.")


# --------------------------------------------------------------------------
# Main flow
# --------------------------------------------------------------------------
selection = load_document()
if selection is None:
    st.stop()

data, filename = selection

if st.button("Analyze contract", type="primary"):
    # --- Extraction -------------------------------------------------------
    try:
        document = process_document(data, filename)
    except DocumentValidationError as error:
        st.error(f"The file was rejected: {error}")
        st.stop()
    except DocumentExtractionError as error:
        st.error(f"The document could not be read: {error}")
        st.stop()
    except Exception as error:  # Last resort: never show a stack trace.
        st.error(f"Unexpected problem while processing the document: {error}")
        st.stop()

    show_document_information(document)

    if not document.has_text_layer:
        st.error(
            "No readable text could be extracted, so no clause or risk "
            "conclusion can be drawn from this document."
        )
        st.stop()

    show_text_preview(document)
    show_clause_preview(document)

    # --- Analysis (unchanged classification and risk rules) ---------------
    findings = audit_document(document)
    if not findings:
        st.warning("No usable text blocks found. No risk conclusion can be drawn.")
        st.stop()

    df = pd.DataFrame(findings)
    counts = df["Risk"].value_counts().reindex(RISK_LEVELS, fill_value=0)

    st.subheader("Risk summary")
    col_a, col_b, col_c, col_d = st.columns(4)
    col_a.metric("Clauses analysed", len(df))
    col_b.metric("High risk", int(counts["High"]))
    col_c.metric("Needs review", int(counts["Review"]))
    col_d.metric("Low risk flags", int(counts["Low"]))

    st.bar_chart(counts.rename("Count"))

    missing = set(PLAYBOOK) - set(df["Clause type"])
    if missing:
        st.warning(
            "Target clauses not detected: "
            + ", ".join(sorted(missing))
            + ". This does not prove they are absent."
        )

    st.subheader("Evidence and risk findings")
    st.dataframe(df, hide_index=True, width="stretch")

    for finding in findings:
        header = (
            f"{finding['Risk']} | {finding['Clause type']} | "
            f"Page {finding['Page']} | {finding['Section']}"
        )
        with st.expander(header):
            st.write(finding["Original text"])
            st.write("Finding: " + finding["Reason"])
            st.write("Playbook: " + finding["Playbook"])
            if finding["Warnings"]:
                st.warning(finding["Warnings"])

    st.caption(
        "Low flags do not establish that a contract is safe. The prototype may "
        "miss clauses or exceptions, and cannot read scanned documents."
    )
