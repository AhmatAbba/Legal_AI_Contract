"""Functional tests for the LegalGuard AI audit pipeline.

These are behaviour tests on a small fictional contract and hand-written
clauses. They confirm that the code does what the rules say - they are **not**
a model evaluation and no accuracy claim can be derived from them.

Run with:  python -m pytest -v
"""

from __future__ import annotations

import pytest

from legalguard.auditor import audit
from legalguard.classifier import classify
from legalguard.config import SAMPLE_CONTRACT, UNCLASSIFIED
from legalguard.extraction import extract_pages, split_clauses
from legalguard.risk import assess


# --------------------------------------------------------------------------
# End-to-end pipeline
# --------------------------------------------------------------------------
def test_sample_contract_end_to_end() -> None:
    """The fictional sample must produce the documented findings, in order."""
    pages = extract_pages(SAMPLE_CONTRACT.read_bytes(), SAMPLE_CONTRACT.name)
    findings = audit(pages)

    assert [(f["Clause type"], f["Risk"]) for f in findings] == [
        ("Termination", "High"),
        ("Liability", "High"),
        ("Indemnification", "Low"),
        (UNCLASSIFIED, "Review"),
    ]


def test_every_finding_cites_its_page() -> None:
    """Traceability: no finding may be reported without a source page."""
    pages = extract_pages(SAMPLE_CONTRACT.read_bytes(), SAMPLE_CONTRACT.name)

    for finding in audit(pages):
        assert finding["Page"] >= 1
        assert finding["Original text"].strip()


# --------------------------------------------------------------------------
# Risk rules
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("clause_type", "text", "expected"),
    [
        # Termination
        ("Termination", "Either party may terminate with 10 days notice.", "High"),
        ("Termination", "Either party may terminate with 30 days notice.", "Low"),
        ("Termination", "The supplier may terminate without prior notice.", "High"),
        # Liability
        ("Liability", "Total liability is limited to $10000.", "Low"),
        ("Liability", "Liability is limited to $10000 except for negligence.", "Review"),
        ("Liability", "The supplier shall have unlimited liability.", "High"),
        # Indemnification
        ("Indemnification", "The supplier will indemnify the customer.", "Review"),
        (
            "Indemnification",
            "The contractor shall indemnify the client regardless of fault.",
            "High",
        ),
        # Fallback
        (UNCLASSIFIED, "The customer will pay invoices monthly.", "Review"),
    ],
)
def test_risk_rules(clause_type: str, text: str, expected: str) -> None:
    """Each rule must return its documented risk level."""
    assert assess(clause_type, text)[0] == expected


def test_assess_always_returns_a_reason() -> None:
    """Every risk level must come with a human-readable explanation."""
    risk, reason = assess("Liability", "Total liability is limited to $10000.")
    assert risk in {"High", "Review", "Low"}
    assert len(reason) > 10


# --------------------------------------------------------------------------
# Classification
# --------------------------------------------------------------------------
def test_classify_recognises_target_clauses() -> None:
    """Clear examples of the three target categories must be labelled."""
    assert classify("Either party may terminate this agreement with written notice.")[0] == "Termination"
    assert classify("The supplier shall have unlimited liability for all losses.")[0] == "Liability"
    assert classify("The supplier shall indemnify and hold harmless the customer.")[0] == "Indemnification"


def test_classify_rejects_unrelated_text() -> None:
    """Text unlike any reference phrase must fall back to manual review."""
    label, score = classify("The canteen serves lunch between noon and two o'clock.")
    assert label == UNCLASSIFIED
    assert 0.0 <= score <= 1.0


# --------------------------------------------------------------------------
# Extraction and segmentation
# --------------------------------------------------------------------------
def test_text_file_is_one_page() -> None:
    """A .txt contract is treated as a single page numbered 1."""
    pages = extract_pages(b"Some contract text here.", "contract.txt")
    assert pages == [(1, "Some contract text here.")]


def test_split_clauses_drops_short_noise() -> None:
    """Headers and page numbers are too short to count as clauses."""
    text = "1. Termination\n\nEither party may terminate this agreement with notice.\n\n2"
    clauses = list(split_clauses(text))
    assert clauses == ["Either party may terminate this agreement with notice."]


def test_split_clauses_breaks_up_long_blocks() -> None:
    """A very long unstructured block is split into sentences."""
    sentence = "The supplier shall deliver the goods on time to the customer. "
    clauses = list(split_clauses(sentence * 20))
    assert len(clauses) > 1
