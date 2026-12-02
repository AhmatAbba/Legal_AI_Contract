"""Audit orchestration: the pipeline that ties every step together.

Pipeline
--------
``pages -> split into clauses -> classify each clause -> assess its risk -> rows``

Each output row keeps the original text and its page number so that every
finding is traceable back to the source document. This module is the single
public entry point used by both the Streamlit app and the test suite.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, Iterable, List

from legalguard.classifier import classify
from legalguard.config import PLAYBOOK
from legalguard.extraction import Page, split_clauses
from legalguard.risk import assess

if TYPE_CHECKING:  # Import only for type checkers, to avoid a circular import.
    from legalguard.documents.models import ExtractedDocument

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

#: Column order for the Phase 3 audit, which carries document structure.
DOCUMENT_COLUMNS: List[str] = [
    "Clause ID",
    "Page",
    "Section",
    "Clause type",
    "Risk",
    "Similarity",
    "Original text",
    "Reason",
    "Playbook",
    "Warnings",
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


def audit_document(document: "ExtractedDocument") -> List[Finding]:
    """Run the audit over a document processed by the Phase 3 pipeline.

    Same classification and risk rules as :func:`audit`, but each finding also
    carries the clause identifier, its section heading and any extraction
    warnings, so a reader can trace it back to the exact place in the file.

    Args:
        document: Result of
            :func:`legalguard.documents.process_document`.

    Returns:
        A list of findings in document order, one per extracted clause. Each
        finding has the keys listed in :data:`DOCUMENT_COLUMNS`.

    Note:
        An empty list means no clause-sized unit was found. That is **not**
        evidence that the contract is free of risk.
    """
    findings: List[Finding] = []

    for clause in document.clauses:
        clause_type, similarity = classify(clause.normalized_text)
        risk, reason = assess(clause_type, clause.normalized_text)

        findings.append(
            {
                "Clause ID": clause.clause_id,
                "Page": clause.page_label,
                "Section": clause.heading,
                "Clause type": clause_type,
                "Risk": risk,
                "Similarity": round(similarity, 3),
                "Original text": clause.normalized_text,
                "Reason": reason,
                "Playbook": PLAYBOOK.get(clause_type, "Manual review"),
                "Warnings": " ".join(clause.extraction_warnings),
            }
        )

    return findings
