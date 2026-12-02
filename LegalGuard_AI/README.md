# LegalGuard AI | NLP assignment project 12

Version 0.1: educational baseline, not legal advice. The example playbook takes a balanced commercial-contract perspective; it is not based on a particular jurisdiction or approved by a lawyer.

## Run on Windows (Command Prompt)
Install Python 3.11 or 3.12 if needed. Open the extracted project folder in File Explorer, type `cmd` into its address bar and press Enter. Then run these commands individually:

```
py -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python -m unittest test_auditor -v
python -m streamlit run app.py
```

If the browser does not open, visit http://localhost:8501. Click Analyze contract with the fictional sample selected. Stop the server with Ctrl+C. If `py` is not available but Python is installed, use `python -m venv .venv` instead.

## Files
- `app.py`: interactive Streamlit interface.
- `auditor.py`: PDF extraction, segmentation, TF-IDF reference matching, cosine similarity, rule-based playbook.
- `sample_contract.txt`: fictional contract for demonstration.
- `test_auditor.py`: small functional test suite, not a model evaluation.
- `requirements.txt`: package dependencies.

## NLP approach
TF-IDF converts clauses and hand-written reference phrases into numeric vectors. Cosine similarity matches a clause to its closest reference. A minimum similarity threshold of 0.38 (not calibrated) routes weak matches to manual review. Risk is assigned separately with transparent rules. Results include original text and page numbers. No LLM or paid API is needed.

## Next development steps
1. Collect public, labeled contract clauses and split by document for evaluation. Evaluate classification with precision, recall and F1. Independently label risk examples against the playbook.
2. Improve segmentation and multi-label classification, test negations, exceptions, cross-references, missing clauses and scanned documents. Consider a pretrained semantic model.
3. Test the UI and deploy to Azure or AWS after checking account access, costs and privacy. Deployment has not been performed.

## Limits
This baseline only targets termination, liability and indemnification. It uses 12 synthetic reference phrases; similarity scores are not probabilities. Low means apparent agreement with one example rule, not overall safety. It is not robust to complex wording, mixed clauses, tables, cross-page clauses, or scanned PDFs. Use public or fictional contracts. No application-level authentication is provided.
