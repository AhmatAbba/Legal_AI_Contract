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
from legalguard.playbook import assess_rule, candidate_types, VERSION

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


def audit_document_trained(document: "ExtractedDocument") -> List[Finding]:
    """Audit using the trained classifier and explicit candidate review flags.

    The legacy audit API stays available for reproducibility. Model errors
    propagate to the caller instead of silently switching classifiers.
    """
    from legalguard.ml_inference import classify_clause, load_model

    load_model()  # Fail visibly before analysis if the model is unavailable.
    findings: List[Finding] = []
    for clause in document.clauses:
        text = clause.normalized_text
        result = classify_clause(text)
        kind = result["category"]
        candidate = result["indemnification_candidate"]
        evidence = result["evidence"]
        risk, reason = "Review", "Classification needs manual verification."
        rules = [kind] if kind in PLAYBOOK else []
        cues = candidate_types(text)
        if candidate and "Indemnification" not in cues:
            cues.append("Indemnification")
        for cue in cues:
            if cue not in rules:
                rules.append(cue)
        assessments = [(k, assess_rule(k, text)) for k in rules]
        if assessments:
            chosen_kind, chosen = max(assessments, key=lambda entry: {"Low": 0, "Review": 1, "High": 2}[entry[1].level])
            risk = chosen.level
            reason = " | ".join(f"{k}: {finding.reason}" for k, finding in assessments)
            if risk == "Low" and (result["requires_review"] or clause.extraction_warnings or any(k != kind for k in rules)):
                risk = "Review"
                reason += " Classification or extraction requires verification."
        elif kind == "Other" and not result["requires_review"] and not clause.extraction_warnings:
            risk, reason = "Not assessed", "Outside the three target categories; not a safety finding."
        if result["requires_review"]:
            reason += " " + result["reason"]
        findings.append({
            "Clause ID": clause.clause_id,
            "Page": clause.page_label,
            "Section": clause.heading,
            "Clause type": kind,
            "Model prediction": result.get("model_prediction", kind),
            "Model score (%)": result["confidence"],
            "Alternative category": result.get("alternative_category", "n/a"),
            "Alternative score (%)": result.get("alternative_score"),
            "Indemnification candidate": candidate,
            "Evidence": "; ".join(evidence),
            "Risk": risk,
            "Candidate types": ", ".join(cues),
            "Rule IDs": ", ".join(f.rule_id for _, f in assessments),
            "Rule evidence": " | ".join(f"{f.rule_id}: {f.evidence}" for _, f in assessments if f.evidence),
            "Suggested review": " | ".join(dict.fromkeys(f.action for _, f in assessments)) or "Inspect manually if relevant.",
            "Playbook version": VERSION,
            "Original text": clause.original_text,
            "Reason": reason,
            "Playbook": " | ".join(f"{k}: {PLAYBOOK[k]}" for k in rules) or "Manual review / outside scope",
            "Warnings": " ".join(clause.extraction_warnings),
        })
    return findings
