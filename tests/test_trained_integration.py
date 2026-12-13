"""Tests for the trained-model audit adapter, using deterministic predictions."""
from types import SimpleNamespace

import numpy as np
import pytest

from legalguard import ml_inference
from legalguard.auditor import audit_document_trained
from legalguard.documents.models import ExtractedClause


class FakeModel:
    classes_ = np.array(["indemnification", "liability", "other", "termination"])

    def __init__(self, scores):
        self.scores = scores

    def predict_proba(self, texts):
        return np.array([self.scores for _ in texts])


def run(monkeypatch, text, scores, warnings=()):
    monkeypatch.setattr(ml_inference, "load_model", lambda: FakeModel(scores))
    clause = ExtractedClause("C0001", "1", "Test", text, text, 1, 2,
                             "example.pdf", 0, len(text), warnings)
    return audit_document_trained(SimpleNamespace(clauses=[clause]))[0]


def test_high_risk_termination_keeps_source(monkeypatch):
    row = run(monkeypatch, "Either party may terminate without notice.", [.02, .02, .04, .92])
    assert row["Risk"] == "High"
    assert row["Page"] == "1-2"
    assert row["Clause type"] == "Termination"
    assert row["Model score (%)"] == 92
    assert "Similarity" not in row


def test_other_is_not_a_safety_finding(monkeypatch):
    row = run(monkeypatch, "Invoices must be paid within thirty days.", [.02, .02, .92, .04])
    assert row["Risk"] == "Not assessed"


def test_low_score_abstains(monkeypatch):
    row = run(monkeypatch, "Ambiguous contractual wording.", [.20, .20, .25, .35])
    assert row["Risk"] == "Review"
    assert row["Clause type"] == "Uncertain"
    assert row["Model prediction"] == "Termination"


def test_candidate_not_hidden_by_other(monkeypatch):
    row = run(monkeypatch, "Supplier shall indemnify the buyer for any and all losses.", [.02, .02, .92, .04])
    assert row["Clause type"] == "Other"
    assert row["Indemnification candidate"] is True
    assert row["Risk"] == "High"
    assert "indemnify" in row["Evidence"]
    assert "Indemnification" in row["Playbook"]


def test_mutual_indemnity_still_needs_review(monkeypatch):
    row = run(monkeypatch, "Each party shall indemnify the other for third-party claims caused by its negligence.", [.95, .01, .02, .02])
    assert row["Risk"] == "Review"


def test_extraction_warning_prevents_low(monkeypatch):
    row = run(monkeypatch, "Either party may terminate with 30 days written notice.", [.02, .02, .04, .92], ("Partial text",))
    assert row["Risk"] == "Review"
    assert row["Warnings"] == "Partial text"


def test_missing_model_not_silently_replaced(monkeypatch):
    def fail():
        raise FileNotFoundError("Missing artifact")
    monkeypatch.setattr(ml_inference, "load_model", fail)
    with pytest.raises(FileNotFoundError):
        audit_document_trained(SimpleNamespace(clauses=[]))
