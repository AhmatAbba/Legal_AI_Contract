"""Regression tests on illustrative clauses, not a legal accuracy benchmark."""
import pytest
from legalguard.playbook import assess_rule, candidate_types
from test_trained_integration import run


@pytest.mark.parametrize('kind,text,level', [
    ('Termination', 'Either party may terminate on 30 days written notice.', 'Low'),
    ('Termination', 'Either party may terminate with 10 days notice.', 'High'),
    ('Termination', 'Either party may not terminate without notice.', 'Review'),
    ('Termination', 'Either party may terminate without notice for breach.', 'Review'),
    ('Termination', 'Either party may terminate with 30 days notice except for breach.', 'Review'),
    ('Termination', 'Either party may terminate after 30 days, with 5 days notice.', 'High'),
    ('Termination', 'Either party may terminate with 30 days notice or 10 days notice.', 'Review'),
    ('Termination', 'Either party may terminate with up to 30 days notice.', 'Review'),
    ('Liability', 'Total liability is capped at USD 50000.', 'Low'),
    ('Liability', 'Total liability shall be unlimited.', 'High'),
    ('Liability', 'Total liability shall not be unlimited.', 'Review'),
    ('Liability', 'Total liability is limited to [*] under section 5.', 'Review'),
    ('Liability', 'Total liability is limited to damages in section 5.', 'Review'),
    ('Liability', 'Total liability is limited to $10000 except for fraud.', 'Review'),
    ('Indemnification', 'The supplier shall indemnify the buyer for any and all losses.', 'High'),
    ('Indemnification', 'Each party shall indemnify the other for third-party claims caused by its negligence.', 'Low'),
    ('Indemnification', 'Supplier shall not indemnify buyer for any and all losses.', 'Review'),
    ('Indemnification', 'Supplier shall hold buyer harmless.', 'Review'),
])
def test_rule_cases(kind,text,level):
    result = assess_rule(kind, text)
    assert result.level == level
    assert result.rule_id and result.reason and result.action
    if level != 'Review':
        assert result.evidence


def test_multiple_retrieval_cues():
    assert set(candidate_types('Either party may terminate; liability is unlimited.')) == {'Termination','Liability'}


def test_rule_candidate_survives_other_prediction(monkeypatch):
    row = run(monkeypatch, 'The supplier may terminate without notice.', [.02,.02,.92,.04])
    assert row['Clause type'] == 'Other'
    assert row['Risk'] == 'High'
    assert 'TERM-03' in row['Rule IDs']
    assert 'without notice' in row['Rule evidence']


def test_multiple_rules_retained(monkeypatch):
    row = run(monkeypatch, 'Either party may terminate on 30 days notice; liability is unlimited.', [.02,.02,.04,.92])
    assert row['Risk'] == 'High'
    assert 'TERM-05' in row['Rule IDs'] and 'LIAB-03' in row['Rule IDs']


def test_other_candidate_never_low(monkeypatch):
    row = run(monkeypatch, 'Total liability is capped at USD 50000.', [.02,.02,.92,.04])
    assert row['Risk'] == 'Review'
