import pandas as pd
from legalguard.dashboard import filter_findings, target_counts, safe_csv


def rows():
    return pd.DataFrame([
        {"Clause type":"Other", "Candidate types":"Indemnification", "Risk":"High", "Original text":"=formula", "Rule IDs":"IND-03", "Indemnification candidate":True},
        {"Clause type":"Termination", "Candidate types":"Termination, Liability", "Risk":"High", "Original text":"terminate without notice", "Rule IDs":"TERM-03" ,"Indemnification candidate":False},
        {"Clause type":"Other", "Candidate types":"", "Risk":"Not assessed", "Original text":"invoice", "Rule IDs":"", "Indemnification candidate":False},
    ])


def test_candidates_counted_even_when_model_predicts_other():
    assert target_counts(rows()) == {"Termination":1,"Liability":1,"Indemnification":1}


def test_filter_candidate_and_search():
    result = filter_findings(rows(), ["High"], ["Indemnification"], "ind-03")
    assert len(result) == 1 and result.iloc[0]["Clause type"] == "Other"


def test_empty_filter():
    assert filter_findings(rows(), [], ["Other"]).empty


def test_safe_csv():
    assert "'=formula" in safe_csv(rows()).decode("utf-8-sig")


def test_three_clause_demo_flags_all_required_types(monkeypatch):
    from pathlib import Path
    from legalguard import ml_inference
    from legalguard.documents import process_document
    from legalguard.auditor import audit_document_trained
    from test_trained_integration import FakeModel
    # Simulate a classifier that misses all target clauses. The playbook's
    # linguistic retrieval should still surface all three explicit deviations.
    monkeypatch.setattr(ml_inference, 'load_model', lambda: FakeModel([.02,.02,.92,.04]))
    path = Path(__file__).resolve().parents[1] / 'data/samples/three_clause_demo.txt'
    findings = audit_document_trained(process_document(path.read_bytes(), path.name))
    for rule in ['TERM-03', 'LIAB-03', 'IND-03']:
        assert any(rule in r['Rule IDs'] and r['Risk'] == 'High' for r in findings)
