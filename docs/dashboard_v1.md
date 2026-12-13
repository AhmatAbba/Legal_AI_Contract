# Phase 6 dashboard

The interface uses the existing trained audit engine without changing the model or
playbook. It supports a high-risk fictional demonstration, original sample,
and PDF/DOCX/TXT uploads. Risk and candidate coverage charts summarize distinct
clauses (category coverage may overlap). Filters and exports persist during
Streamlit reruns; switching documents or clearing the analysis drops the stored
result. Documents are not written to disk by this app. Session state contains
contract text while the analysis is active: use public or fictional documents only.

## Demonstration

Choose High-risk demo (all three types) and click Analyze contract. Verify that
High findings include TERM-03 (without notice), LIAB-03 (unlimited liability),
and IND-03 (broad indemnification). Check candidate types and rule evidence even
if the NLP model predicts a different class. The payment clause is outside the
three target categories and may be uncertain. No overall legal safety judgment
is made. Try filtering to Indemnification and searching IND-03; download a CSV.

## Verification

The test suite was run on a reconstructed project on Linux. A locally reproduced
TF-IDF model (same recipe, supplied training dataset, different environment)
flagged the three expected rule IDs as High on the fictional sample. This is a
functional demonstration, not an independent accuracy benchmark. The exact
Windows-trained model artifact was not supplied. Streamlit was unavailable in
the test environment, so browser appearance and interactions require local
verification. Existing classifier test metrics are read from the user's JSON
file and are not new measurements of the hybrid system.
