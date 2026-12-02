# ⚖️ LegalGuard AI

**Intelligent Legal Contract Analysis and Risk Detection System**

Assignment: Project #12 — Legal Contract Clause & Risk Auditor
Category: Retrieval-Augmented Generation (RAG) and Information Extraction
Version: 0.2.0 (Phase 1 — project initialisation complete)

---

## ⚠️ Important disclaimer

This is an **educational prototype**, not legal advice.

The system compares contract wording against an **illustrative playbook** that
takes a balanced commercial perspective. That playbook is not based on any
particular jurisdiction and has not been approved by a lawyer. A finding of
"High risk" means *"this wording deviates from the example rule"* — never
*"this clause is unlawful"*. A finding of "Low" does **not** mean the contract
is safe.

Use **fictional or public** documents only. Verify every result manually.

---

## What it does

1. Reads a contract (text-based PDF or UTF-8 `.txt`) and keeps page numbers.
2. Splits each page into clause-sized text blocks.
3. Classifies each block as **Termination**, **Liability**, **Indemnification**
   or *Unclassified*, using TF-IDF vectors and cosine similarity.
4. Checks the wording against the matching playbook rule with transparent,
   readable regular expressions.
5. Reports each finding with its risk level, plain-English reason, source page
   and original text.

No LLM, no paid API and no GPU are required.

---

## Quick start (Windows)

Open the project folder in a terminal, then run these commands one at a time.

```bat
:: 1. Create the virtual environment (only needed once)
python -m venv .venv

:: 2. Activate it
.venv\Scripts\activate.bat

:: 3. Install dependencies
python -m pip install -r requirements-dev.txt

:: 4. Run the tests
python -m pytest

:: 5. Launch the web application
python -m streamlit run app.py
```

In **PowerShell**, step 2 is `.\.venv\Scripts\Activate.ps1`.
In **Git Bash**, step 2 is `source .venv/Scripts/activate`.

The browser should open automatically. If not, visit <http://localhost:8501>.
Leave the "Use the fictional sample contract" box ticked and click
**Analyze contract**. Stop the server with `Ctrl+C`.

> If you only want to run the app (not the tests), install
> `requirements.txt` instead of `requirements-dev.txt`.

---

## Project structure

```
LegalGuard_AI_Starter/
├── app.py                      # Streamlit user interface (presentation only)
├── legalguard/                 # The analysis package
│   ├── __init__.py             # Public API re-exports
│   ├── config.py               # Paths, thresholds, reference phrases, playbook
│   ├── extraction.py           # PDF/TXT reading + clause segmentation
│   ├── classifier.py           # TF-IDF + cosine similarity clause classifier
│   ├── risk.py                 # Rule-based risk assessment
│   └── auditor.py              # Pipeline orchestration (public entry point)
├── data/
│   ├── samples/
│   │   └── sample_contract.txt # Fictional contract for demos and tests
│   └── uploads/                # User uploads (git-ignored, never committed)
├── tests/
│   └── test_auditor.py         # Functional test suite
├── docs/                       # Reports and diagrams (added in later phases)
├── requirements.txt            # Runtime dependencies
├── requirements-dev.txt        # Runtime + testing dependencies
├── pyproject.toml              # Project metadata and pytest configuration
├── .gitignore
└── README.md
```

### Why this structure?

The analysis code is separated from the interface for two practical reasons:

- **Testability** — `legalguard/` can be tested without starting a web server.
- **Replaceability** — upgrading from TF-IDF to Sentence Transformers in a
  later phase only requires rewriting `classifier.py`. Nothing else changes.

---

## The NLP approach (in plain English)

**TF-IDF** turns a sentence into a list of numbers. Words that are common in
one clause but rare across all clauses get a high weight, so distinctive legal
terms such as *"indemnify"* matter more than *"the"*.

**Cosine similarity** measures the angle between two of those number lists.
A score of 1.0 means the wording is essentially identical; 0.0 means nothing in
common.

Each incoming clause is compared against 12 hand-written reference phrases.
The closest match wins — unless its score is below the threshold of **0.38**,
in which case the clause is marked *Unclassified* and sent to manual review.

> That 0.38 threshold was chosen by hand on the sample contract. It is **not**
> statistically calibrated, and the similarity score is **not** a probability
> or a confidence value.

Risk is then decided by **separate, readable rules** rather than by the model.
This is a deliberate design choice: a reviewer can read `risk.py` and see
exactly why a clause was flagged, which a black-box model cannot offer.

---

## Testing

```bat
python -m pytest          # run everything
python -m pytest -q       # quiet output
```

The suite covers the end-to-end pipeline on the fictional contract, each risk
rule, the classifier's accept/reject behaviour, and clause segmentation.

> These are **functional tests**, not a model evaluation. They confirm the code
> behaves as documented. No accuracy, precision or recall figure can be derived
> from them.

---

## Roadmap

| Phase | Goal | Status |
|------:|------|--------|
| 1 | Project initialisation, structure, environment, tests | ✅ Complete |
| 2 | Improved PDF handling and clause segmentation | ⬜ Not started |
| 3 | Plotly visualisations and downloadable reports | ⬜ Not started |
| 4 | Semantic models (Sentence Transformers / LegalBERT) | ⬜ Not started |
| 5 | Evaluation on labelled public clauses (precision/recall/F1) | ⬜ Not started |
| 6 | Azure deployment | ⬜ Not started — **requires approval** |

Nothing has been deployed to any cloud provider.

---

## Known limitations

- Covers only three clause types: termination, liability, indemnification.
- Uses 12 synthetic reference phrases; similarity scores are not probabilities.
- Not robust to complex wording, mixed clauses, tables, clauses spanning
  several pages, or cross-references.
- **Scanned / image-only PDFs produce no text** — OCR is not implemented. The
  app warns when a page yields no extractable text.
- Password-protected PDFs are rejected.
- No application-level authentication; do not expose it publicly with real
  contracts.

---

## Security notes

- No API keys or passwords are used or stored anywhere in this project.
- `.gitignore` excludes `.venv/`, `.env*`, `*.key`, `*.pem`,
  `.streamlit/secrets.toml` and everything in `data/uploads/`.
- Only the fictional contracts in `data/samples/` are tracked by Git.
