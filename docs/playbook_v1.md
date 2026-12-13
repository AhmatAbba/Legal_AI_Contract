# LegalGuard AI: illustrative playbook v1.0

The playbook is an educational commercial-contract review policy, not a law,
legal opinion, or lawyer-approved standard. It evaluates extracted clause text,
not the enforceability of an entire agreement. The original `risk.py` and
legacy audit functions remain unchanged for baseline reproduction.

| Category | Illustrative expectation | Example deviation |
| --- | --- | --- |
| Termination | Mutual ordinary termination notice of at least 30 days | No notice or shorter notice |
| Liability | Explicit monetary cap or fee/contract-value basis | Unlimited liability |
| Indemnification | Mutual, limited third-party obligations linked to fault | Broad obligations regardless of fault |

The trained classifier and text cues identify candidate categories independently.
The rules evaluate each applicable category, retaining rule IDs, matched evidence,
reasons and suggested review actions. Where multiple rules apply, the strongest
flag is shown; all applicable findings are kept in the row. The model prediction
is not silently overwritten. Rule candidates are not proof of a category.

High = possible deviation; Review = ambiguity or insufficient evidence;
Low = apparent local match only; Not assessed = outside detected scope.
Exceptions, redactions, cross-references and conflicting language require review.
Low is downgraded to Review for uncertain classification, extraction warnings,
or candidate/model disagreement. The 60% model-score threshold remains provisional.
The CSV export neutralizes common spreadsheet formula prefixes. Uploaded text
remains untrusted, and exported reports can contain confidential material.

## Verification and limits

Run `python -m pytest -q`. The 22 new tests cover examples of the three categories,
negation, ambiguous terms, redactions and rule routing. They are behavior tests,
not estimates of legal accuracy. The full test suite passed 169 tests in the
Linux development environment. The demo audit ran using a locally reproduced
model artifact. The user's Windows artifact and interactive Streamlit UI require
local verification; Streamlit was not installed in this test environment.

Rules do not resolve multi-clause references, all negation forms, language
variation, or complex exceptions. They may overflag or miss obligations. The
original 95.08% classifier accuracy is not a measure of playbook or hybrid audit
performance. Indemnification lacks validated real-world model performance.
Only public or fictional contracts should be used in the educational deployment.
