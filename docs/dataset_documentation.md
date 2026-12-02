# Dataset Documentation — LegalGuard AI (Phase 2)

All figures in this document were produced by
`python scripts/prepare_dataset.py` and are stored in
[`dataset_statistics.json`](dataset_statistics.json). Nothing here is estimated
or hand-written.

Build date: 2 December 2026 · Seed: 42 · Pipeline version: 0.3.0

---

## 1. Sources and licences

| Item | Detail |
|------|--------|
| Primary dataset | Contract Understanding Atticus Dataset (**CUAD v1**) |
| Publisher | The Atticus Project |
| Official page | <https://www.atticusprojectai.org/cuad> |
| Repository used | <https://huggingface.co/datasets/theatticusproject/cuad> |
| File downloaded | `CUAD_v1/CUAD_v1.json` (40,128,638 bytes) |
| **Licence** | **CC BY 4.0** — free to use and adapt **with attribution** |
| Contents | 510 commercial contracts from public EDGAR filings, annotated by lawyers across 41 categories |

### Required attribution

> Contract Understanding Atticus Dataset (CUAD) v1 — The Atticus Project,
> licensed under CC BY 4.0. <https://www.atticusprojectai.org/cuad>

This attribution must appear in the final report, the presentation, and the
application's About section.

### Secondary source — synthetic indemnification

CUAD contains **no indemnification category** (verified by the automated test
`test_real_cuad_has_no_indemnification_category`). The 60 indemnification
examples in this dataset were therefore **written by the project author** for
this assignment. They are fictional, have **not been reviewed by a lawyer**,
and every one is flagged `is_synthetic = True`.

---

## 2. Raw dataset facts

| Measure | Value |
|---------|-------|
| Contracts in CUAD v1 | **510** |
| Questions asked (510 × 41) | **20,910** |
| Questions with no answer (`is_impossible`) | **14,208** |
| Annotated answer spans | **13,823** |
| Distinct categories | **41** |

An "answer span" is a passage a lawyer highlighted as belonging to a category.
These spans are the raw material for our clause dataset.

---

## 3. Category mapping

The project uses four categories. CUAD's 41 are collapsed into them, and the
**original CUAD label is always preserved** in the `original_label` column so
every decision stays auditable and reversible.

### Termination ← 3 CUAD categories

| CUAD category | Meaning |
|---------------|---------|
| `Termination For Convenience` | A party may end the contract without cause |
| `Notice Period To Terminate Renewal` | How much warning is required |
| `Post-Termination Services` | Duties that survive termination |

### Liability ← 2 CUAD categories

| CUAD category | Meaning |
|---------------|---------|
| `Cap On Liability` | An explicit ceiling on damages |
| `Uncapped Liability` | Exposure with no ceiling |

### Indemnification ← 0 CUAD categories

Not present in CUAD. Supplied entirely by flagged synthetic examples.

### Other ← the remaining 31 CUAD categories

Everything else: `License Grant`, `Audit Rights`, `Anti-Assignment`,
`Insurance`, `Governing Law`, `Non-Compete`, and so on.

### Dropped — 5 metadata categories

`Document Name`, `Parties`, `Agreement Date`, `Effective Date`,
`Expiration Date`.

These annotations extract **entities and dates** ("ACME Corporation",
"1 June 2015"), not contractual obligations. `Parties` alone contributes 2,554
spans — keeping them would have filled the `Other` class with company names and
taught a classifier to recognise company names instead of clause types. This is
a deliberate, documented exclusion, not silent filtering.

---

## 4. Processing pipeline

Run with `python scripts/prepare_dataset.py --download`.

| Step | Module | Rows after step |
|------|--------|-----------------|
| Raw answer spans | — | 13,823 |
| 1. Map categories, drop 5 metadata categories | `mapping.py` | 9,358 |
| 2. Clean formatting | `preprocessing.py` | 9,358 |
| 3. Drop empty records and fragments < 5 words | `preprocessing.py` | 9,310 (−48) |
| 4. Add synthetic indemnification | `synthetic.py` | 9,370 (+60) |
| 5. Remove duplicate clause texts | `preprocessing.py` | 8,157 (−1,213) |
| 6. Handle missing values, assign `clause_id` | `preprocessing.py` | 8,157 |
| 7. Split by contract | `splits.py` | 8,157 |
| 8. Validate + leakage check | `preprocessing.py`, `splits.py` | 8,157 ✅ |

### Text cleaning — what we do and deliberately do not do

**Applied:** Unicode NFKC normalisation, control-character removal, EDGAR page
marker removal (`<PAGE>`), removal of filler runs (`-----`), whitespace
collapsing.

**Deliberately NOT applied**, because legal meaning depends on them:

| Common NLP step | Why it is skipped |
|-----------------|-------------------|
| Lower-casing | Kept for display; the classifier lower-cases internally |
| Stop-word removal | Would delete *"not"*, *"no"*, *"shall not"* — the words that reverse a clause's meaning |
| Stemming / lemmatisation | Would merge *indemnify* / *indemnified* / *indemnification* and mangle terms of art |
| Punctuation stripping | Would delete `$` and `%`, destroying caps like `$1,000,000` |
| Number removal | Would destroy notice periods (*"30 days"*) and monetary caps |

This is the single most important preprocessing decision in the project: the
Phase 1 risk rules read exactly these features.

---

## 5. Processed dataset

### Structure

| Column | Type | Description |
|--------|------|-------------|
| `clause_id` | str | Unique id, `CL000001` … |
| `contract_id` | str | Source contract title (or `SYNTHETIC_CONTRACT_nn`) |
| `clause_text` | str | Cleaned clause text |
| `clause_type` | str | `Termination` / `Liability` / `Indemnification` / `Other` |
| `original_label` | str | The untouched CUAD category |
| `source` | str | `CUAD_v1` or `synthetic_handwritten` |
| `is_synthetic` | bool | `True` only for the hand-written indemnification data |
| `answer_start` | int | Character offset in the source contract (`-1` if synthetic) |
| `licence` | str | `CC BY 4.0` or `Project-authored, fictional` |
| `split` | str | `train` / `val` / `test` |

**No risk label is assigned here.** Risk comes from the Phase 1 playbook rules,
which are applied separately. A clause category is not a risk level.

### Files produced

| File | Rows | Contents |
|------|-----:|----------|
| `data/processed/clauses.csv` | 8,157 | Everything, real + synthetic |
| `data/processed/train.csv` | 5,714 | **Real only** |
| `data/processed/val.csv` | 1,266 | **Real only** |
| `data/processed/test.csv` | 1,117 | **Real only** |
| `data/processed/synthetic_indemnification.csv` | 60 | Synthetic only |
| `data/samples/dataset_preview.csv` | 20 | Git-tracked format example |

`data/raw/` and `data/processed/` are **git-ignored** — they are large and
fully reproducible from the script.

### Headline statistics

| Measure | Value |
|---------|------:|
| Total clauses | **8,157** |
| Real clauses (CUAD) | 8,097 |
| Synthetic clauses | 60 |
| Total contracts | **485** (473 real + 12 synthetic) |
| Distinct original labels | 37 |
| Missing values | **0** |
| Duplicate clause ids | **0** |
| Duplicate clause texts | **0** |

### Class distribution

| Category | Clauses | Share |
|----------|--------:|------:|
| Other | 6,737 | 82.59 % |
| Liability | 701 | 8.59 % |
| Termination | 659 | 8.08 % |
| Indemnification | 60 | 0.74 % |

### Clause length (words)

| Min | Median | Mean | 90th centile | Max |
|----:|-------:|-----:|-------------:|----:|
| 5 | 43 | 54.6 | 101 | 479 |

### Splits

| Split | Clauses | Contracts | Share | Termination | Liability | Indemnification | Other |
|-------|--------:|----------:|------:|------------:|----------:|----------------:|------:|
| train | 5,759 | 349 | 70.6 % | 476 | 500 | 45 | 4,738 |
| val | 1,276 | 71 | 15.6 % | 113 | 86 | 10 | 1,067 |
| test | 1,122 | 65 | 13.8 % | 70 | 115 | 5 | 932 |

Shares are close to the 70/15/15 target. They are not exact because whole
contracts are kept together, and contracts differ in length.

---

## 6. Why we split by contract

A random clause-level split would put clauses from the **same contract** into
both training and test. Clauses in one contract share drafting style, defined
terms and party names, so a model could score well by recognising the contract
rather than understanding clause types. The reported score would be
**optimistically wrong**. This is called **group leakage**.

Two protections are applied and **verified**, not assumed:

1. `split_by_contract` assigns whole contracts to exactly one split.
2. `check_no_leakage` raises an error if any contract *or* any identical clause
   text appears in two splits.

Exact-duplicate texts are also removed globally before splitting (1,213 rows),
because identical boilerplate appears across many contracts.

---

## 7. Known limitations

### 7.1 Severe class imbalance

`Other` is 82.59 % of the data; `Indemnification` is 0.74 %. A model that
predicts `Other` for everything would be ~83 % "accurate" while being useless.

**Therefore accuracy must not be used as the headline metric.** Report
**per-class precision, recall and F1**, plus a confusion matrix. Phase 4/5
should consider class weighting, resampling, or threshold tuning.

### 7.2 Indemnification is entirely synthetic

There is **no real labelled indemnification data**. Consequences:

- Any indemnification score measures performance on text *we wrote*, which is
  cleaner and more uniform than real contract drafting. It will be
  **optimistic**.
- `train.csv`, `val.csv` and `test.csv` contain **no indemnification at all**
  (they are real-only). Indemnification lives in
  `synthetic_indemnification.csv`, which carries its own `split` column.
- Results must always be reported **twice**: on real data, and on synthetic
  data, clearly labelled.

### 7.3 Annotation spans are not always whole clauses

CUAD spans are lawyer highlights, which are sometimes sub-clause fragments.
A real example from the processed data:

> *"(c) breach of any implied condition as to title or quiet enjoyment; and
> (d) misuse of confidential information."* — labelled `Uncapped Liability`

This is a list fragment, not a self-contained clause. Models trained on it may
behave differently on the whole clauses our Phase 1 segmenter produces. This
**train/serve mismatch** is a real risk to watch.

### 7.4 Redacted text

EDGAR filings redact commercially sensitive terms, which survive as `[ * ]`:

> *"in no event shall the [ * ] paid or payable to Distributor by Google
> pursuant to Clause 4.1 (Payments) exceed the [ * ]."*

The actual monetary cap is missing. Rules that look for a number will not find
one, so such clauses may be wrongly treated as uncapped.

### 7.5 Coverage of contracts

Of 510 contracts, only **473** reach the final dataset:

- **35** had annotations *only* in the dropped metadata categories.
- **2** lost all their clauses to deduplication or the 5-word minimum.

### 7.6 Scope and representativeness

- CUAD is **US commercial contracts** from public filings, in English only.
  Conclusions do not transfer automatically to other jurisdictions, to
  consumer contracts, or to other languages.
- The three Termination sub-categories cover *convenience*, *renewal notice*
  and *post-termination services* — not every way a contract can end.
- Deduplication removed 1,213 rows (13 % of pre-dedup data), showing how much
  boilerplate repeats. Frequency in the dataset does not reflect frequency in
  the real world.

### 7.7 Not legal advice

The dataset supports an **educational prototype**. Category labels are
annotations, not legal conclusions, and nothing here constitutes legal advice.

---

## 8. Reproduction instructions

From the project root, with the virtual environment active:

```bat
:: Download CUAD (~40 MB) and build everything
python scripts/prepare_dataset.py --download

:: Rebuild without re-downloading
python scripts/prepare_dataset.py

:: Rebuild with a different seed (to check split stability)
python scripts/prepare_dataset.py --seed 123

:: Verify the pipeline
python -m pytest tests/test_dataset.py -v
```

The build is **deterministic**: the same seed and the same input file always
produce the same splits. Default seed is `42`.

Runtime is roughly one minute, dominated by parsing the 40 MB JSON file. No
GPU, no paid API and no network access are needed after the download.

---

## 9. Figures

Saved to `docs/figures/` at 150 DPI, suitable for the report and slides.

| File | Shows |
|------|-------|
| `01_class_distribution.png` | Clauses per target category |
| `02_clause_length.png` | Clause length histogram with median |
| `03_split_distribution.png` | Train/val/test composition by category |
| `04_real_vs_synthetic.png` | Real versus synthetic, per category (log scale) |
| `05_original_labels.png` | Top 20 CUAD labels, coloured by mapped category |
| `06_target_categories.png` | The three target categories without `Other` |

Charts use **matplotlib** rather than Plotly: exporting static PNGs from
Plotly 6 requires Kaleido, which needs a Chrome installation, whereas
matplotlib writes PNG files directly. Plotly remains the choice for the
interactive in-app charts in Phase 3.
