"""Audit orchestration: the pipeline that ties every step together.

Pipeline
--------
``pages -> split into clauses -> classify each clause -> assess its risk -> rows``

Each output row keeps the original text and its page number so that every
finding is traceable back to the source document. This module is the single
public entry point used by both the Streamlit app and the test suite.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List

from legalguard.classifier import classify
from legalguard.config import PLAYBOOK
from legalguard.extraction import Page, split_clauses
from legalguard.risk import assess

#: One finding produced by the audit.
Finding = Dict[str, Any]

#: Column order used for the results table and exported reports.
COLUMNS: List[str] = [
    "Page",
    "Clause type",
    "Risk",
    "Similarity",
    "Original text",
    "Reason",
    "Playbook",
]


def audit(pages: Iterable[Page]) -> List[Finding]:
    """Run the full clause-and-risk audit over an extracted document.

    Args:
        pages: ``(page_number, text)`` pairs, as returned by
            :func:`legalguard.extraction.extract_pages`.

    Returns:
        A list of findings, one per detected clause, in document order. Each
        finding is a dictionary with the keys listed in :data:`COLUMNS`.
        An empty list means no usable text block was found - which is *not*
        evidence that the contract is free of risk.
    """
    findings: List[Finding] = []

    for page_number, text in pages:
        for clause in split_clauses(text):
            clause_type, similarity = classify(clause)
            risk, reason = assess(clause_type, clause)

            findings.append(
                {
                    "Page": page_number,
                    "Clause type": clause_type,
                    "Risk": risk,
                    "Similarity": round(similarity, 3),
                    "Original text": clause,
                    "Reason": reason,
                    "Playbook": PLAYBOOK.get(clause_type, "Manual review"),
                }
            )

    return findings
