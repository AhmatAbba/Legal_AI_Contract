# Phase 7 - system verification

## Scope

The 21 fictional engineering scenarios in `scripts/verify_system.py` exercise the actual trained classifier, document extraction, linguistic candidate detection, playbook and audit output. They are not independently lawyer-annotated examples and are not a new estimate of legal or real-world classification accuracy. The scenarios were authored for this known playbook and may resemble existing development tests. The model and risk rules were not retrained or changed in this phase.

Each scenario is converted into a text-based PDF, DOCX or TXT in memory (seven per format). For each target clause the check requires a matching candidate, an allowed risk outcome and the expected source page reference. High-risk results must contain rule evidence. For apparently compliant wording, Low or Review is accepted, since a conservative review is appropriate where classification or context is uncertain. For unrelated text, Not assessed or Review is allowed only if no target category is surfaced.

## Executed results

On the reconstructed Phase 6 project with its locally trained TF-IDF artifact:

- 21 of 21 fictional scenarios met the stated expectations.
- 9 of 9 explicit high-risk scenarios were flagged with evidence (three per required clause type).
- Termination: 6/6; Liability: 6/6; Indemnification: 6/6; Other: 3/3.
- 179 automated regression tests passed (174 existing + 5 new), including end-to-end checks for all three document formats and invalid/oversized file rejection.

Run from the project root:

```powershell
.\.venv\Scripts\python.exe -m scripts.verify_system
.\.venv\Scripts\python.exe -m pytest -q
```

The scenario script regenerates `docs/system_scenario_results.csv` and `docs/system_scenario_summary.json`. The CSV contains fictional texts and observed results, including rule IDs. No confidential user documents are used.

## Upload workflow

The upload control is now visible immediately, with a separate optional sample selector. An uploaded contract takes precedence; removing the upload permits sample selection. Clear analysis resets both selections and the saved result. The default server upload limit is 10 MB, consistent with the default application limit. If the application size limit is customized, the Streamlit server limit should be configured to match.

The app source compiled successfully, but Streamlit was not installed in the evaluation runtime. The interactive browser, file picker, filters, downloads and Windows environment must still be verified locally. Test a public or fictional PDF, DOCX and TXT, confirm the displayed filename and source references, and confirm that switching documents clears stale results.

## Academic reporting

Keep the previously measured 95.08% clause-classification test accuracy and 88.29% macro F1 for the three real-data categories separate from these functional scenario checks. The original model scored 0/5 on the synthetic indemnification test; rule-based retrieval improves coverage of explicit wording but does not establish real-contract performance. Scanned PDFs, non-English contracts, legal enforceability and cross-document exceptions remain outside the validated scope. No Azure deployment has been performed.
