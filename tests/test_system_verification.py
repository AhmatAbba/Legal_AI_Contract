"""Phase 7: full audit regression with the locally trained model."""
from pathlib import Path
import pytest
from legalguard.config import SAMPLE_CONTRACT
from legalguard.documents import process_document, DocumentValidationError
from legalguard.auditor import audit_document_trained
from legalguard.ml_inference import MODEL_PATH
from scripts.verify_system import as_document


@pytest.mark.parametrize('fmt', ['pdf','docx','txt'])
def test_three_required_risks_across_formats(fmt):
    if not MODEL_PATH.exists():
        pytest.skip('Run scripts/train_baseline.py first')
    text = (SAMPLE_CONTRACT.parent/'three_clause_demo.txt').read_text(encoding='utf-8')
    document = process_document(as_document(text,fmt), f'demo.{fmt}')
    rows = audit_document_trained(document)
    for rule in ('TERM-03','LIAB-03','IND-03'):
        matches = [r for r in rows if rule in r['Rule IDs'] and r['Risk']=='High']
        assert matches, rule
        assert all(r['Rule evidence'] for r in matches)
        assert all(r['Page']=='1' if fmt=='pdf' else r['Page']=='n/a' for r in matches)


def test_wrong_pdf_signature():
    with pytest.raises(DocumentValidationError):
        process_document(b'Not a PDF file', 'broken.pdf')


def test_configurable_size_limit(monkeypatch):
    monkeypatch.setenv('LEGALGUARD_MAX_UPLOAD_MB','1')
    with pytest.raises(DocumentValidationError):
        process_document(b'x'*(1024*1024+1), 'large.txt')
