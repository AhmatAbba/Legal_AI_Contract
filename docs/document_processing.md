# Document Processing — LegalGuard AI (Phase 3)

How an uploaded contract becomes a list of traceable clauses.

Every measurement in this document was produced by running the code in this
repository. Nothing is estimated.

---

## 1. Supported formats

| Format | Reader | Real page numbers? | Notes |
|--------|--------|--------------------|-------|
| `.pdf` | PyMuPDF | **Yes** | Text-based PDFs only; scanned pages are detected and reported |
| `.docx` | python-docx | **No** | Paragraphs, heading styles and tables are read in document order |
| `.txt` | built-in | **No** | UTF-8, with or without a byte-order mark |

### Why DOCX and TXT have no page numbers

A DOCX file does not store page boundaries — the word processor decides them at
render time, using the reader's fonts, paper size and margins. A TXT file has
no concept of pages at all.

So for those formats `page_count` is `None` and every clause reports its page
as `"n/a"`. **Page numbers are never invented.** A fabricated reference would
make a finding look verifiable when it is not, which is worse than admitting
the information does not exist.

---

## 2. The pipeline

```
bytes + filename
  1. validate     format, size, magic bytes
  2. read         PDF / DOCX / TXT  ->  text per page
  3. detect       running headers and footers
  4. clean        artefacts, hyphenation, whitespace
  5. join         pages into one text, remembering each page's offsets
  6. segment      headings -> paragraphs -> sentences
  7. map          character offsets back to page numbers
  -> ExtractedDocument
```

### Step 5 is the important one

Phase 1 segmented **page by page**, so a clause interrupted by a page break
became two unrelated fragments — a documented limitation.

Phase 3 joins the pages into one text *before* segmenting, while recording
where each page starts and ends. A clause that crosses a break stays whole, and
because the offsets are kept it can still cite `"pages 3-4"` exactly. Such
clauses also carry a warning so the reader knows to check for lost text.

Pages are joined with a **single** newline, not a blank line: a blank line is a
paragraph boundary, which would have re-introduced the very split being fixed.

---

## 3. Text cleaning

The rule carried over from Phase 2: **clean the formatting, never the meaning.**

### Applied

| Step | Purpose |
|------|---------|
| Unicode NFKC normalisation | Curly quotes, non-breaking spaces, full-width digits |
| Control-character removal | Form feeds and vertical tabs from PDF converters |
| Page-marker removal | `<PAGE>`, `[PAGE 4]` |
| Filler-run removal | `-------`, `_______` form lines |
| Hyphenation repair | `"indemnifi-\ncation"` → `"indemnification"` |
| Header/footer removal | Lines repeating on ≥ 60 % of pages (needs ≥ 3 pages) |
| Whitespace normalisation | Tidy lines; `normalized_text` is single-line |

### Never applied

Lower-casing · stop-word removal · stemming · lemmatisation · punctuation
stripping · number removal.

Each would destroy something the risk rules read: *"not"* reverses meaning,
`$1,000,000` is a liability cap, *"30 days"* is a notice period.

### Preserved by test

`shall` · `must` · `may` · `not` · `except` · `unless` · `$1,000,000.50` ·
`25%` · `30 days` · `[*]` · `[***]` · section numbering.

### Careful cases in hyphenation repair

Two exceptions stop the repair from corrupting real terms:

| Input | Output | Why |
|-------|--------|-----|
| `indemnifi-\ncation` | `indemnification` | artefact of PDF line wrapping |
| `Non-\nCompete` | `Non-Compete` | second part is capitalised — a real compound |
| `30-\nday` | `30-day` | first part is a number — a real compound |

### Header and footer detection

A line counts as a running header or footer when it appears in the top or
bottom three lines of at least 60 % of pages. Restricting the search to those
windows stops a recurring body clause being mistaken for furniture.

Detection is **disabled below three pages**: with one or two pages a repeated
line is far more likely to be genuine content.

Bare page-number lines (`7`, `- 7 -`, `Page 7 of 21`) are always removed.

---

## 4. Clause segmentation

Three layers, applied in order.

### Layer 1 — structure

| Pattern | Example | Detected as |
|---------|---------|-------------|
| Keyword + number | `ARTICLE VII — INDEMNIFICATION` | number `VII`, title `INDEMNIFICATION` |
| Keyword + number | `Section 5 — Termination` | number `5`, title `Termination` |
| Dotted number | `6.1 Limitation of Liability` | number `6.1`, title `Limitation of Liability` |
| Simple number | `1. Termination` | number `1`, title `Termination` |
| Roman numeral | `(IV) Indemnities` | number `IV` |
| Lettered sub-clause | `(a) This limit does not apply…` | number `(a)`, no title |
| ALL-CAPS line | `INDEMNIFICATION` | title `INDEMNIFICATION` |
| Format-declared | DOCX *Heading 1* style | title from the style |

Headings also build a **hierarchy**, so a sub-clause records its parent:
`7.1 General Indemnity` has `parent_section = "VII INDEMNIFICATION"`.

#### Avoiding false headings

A line starting with a number is not automatically a heading:

- `30 days written notice is required.` → **not** a heading (a single number
  must be followed by `.` or `)`)
- `2.5 million dollars shall be paid.` → **not** a heading (the text after the
  number must start with a capital, bracket or quote)

#### DOCX headings come from the file, not from guessing

`Termination` on its own line looks like ordinary prose. But a DOCX file
records that the paragraph uses a *Heading* style, so the reader passes that
list to the segmenter. Using the format's own structure beats a heuristic.

### Layer 2 — paragraphs

Blank lines always separate clauses. This is what lets the engine work on
contracts with **no numbering at all** — a requirement, since many real
contracts have no visible section titles.

### Layer 3 — sentences

Only for units still longer than 120 words. Two safeguards stop conditions
being cut apart:

- **Abbreviations** do not end a sentence: `No.`, `Inc.`, `Ltd.`, `e.g.`,
  `U.S.`, and single initials.
- **Continuations are re-joined.** A fragment starting with *provided*,
  *unless*, *except*, *notwithstanding*, *including* carries the condition that
  qualifies the previous sentence, so it is merged back:

  > "Pay within 30 days. Provided that notice is given."

  stays **one** unit, not two.

### Heading-only units are dropped

A heading on its own line followed by a blank line would become a unit
containing nothing but the heading. It states no obligation, and its number and
title are already attached to the clause that follows, so it is removed as
noise. On the real contract tested this removed 3 of 58 units.

---

## 5. Structured output

### `ExtractedClause`

| Field | Meaning |
|-------|---------|
| `clause_id` | Stable id within the document, `C0001`… |
| `section_number` | `"6.1"`, `"VII"`, `"(a)"` — `None` if undetected |
| `section_title` | `"Limitation of Liability"` — `None` if undetected |
| `original_text` | Exactly as extracted, line breaks kept |
| `normalized_text` | Single-line version used for analysis |
| `page_start` / `page_end` | Real page numbers, or `None` for DOCX/TXT |
| `document_name` | Original file name |
| `character_start` / `character_end` | Offsets into the document text |
| `extraction_warnings` | Problems specific to this clause |
| `parent_section` | Enclosing article heading |
| `sub_segments` | Sentence-level units, for Phase 4 |

The character offsets are **exact**: a test asserts
`full_text[character_start:character_end] == original_text`, so every finding
can be located precisely in the source.

### `ExtractedDocument`

Carries `document_name`, `file_format`, `page_count`, `pages`, `full_text`,
`clauses`, `warnings`, `has_text_layer`, plus `word_count`, `empty_pages` and
`cross_page_clauses`.

---

## 6. Scanned PDFs

A page yielding fewer than 20 characters is treated as having no text layer.
The pipeline distinguishes two cases:

- **Page contains images** → "appears to be a scanned image… OCR is not
  implemented, so any clause on those pages is missing from this analysis."
- **Page contains nothing** → "contains no extractable text."

When *no* page has a text layer the document is returned with zero clauses and
an explicit error, rather than silently reporting "no risks found".

**OCR is a documented future enhancement**, not implemented. Adding it would
mean Tesseract or a cloud OCR service; the latter would send contract text to a
third party, which conflicts with the privacy stance below.

---

## 7. Privacy and security

| Control | Implementation |
|---------|----------------|
| Format allow-list | Only `.pdf`, `.docx`, `.txt` are accepted |
| Size limit | 10 MB default, configurable via `LEGALGUARD_MAX_UPLOAD_MB` |
| Content/extension match | Magic bytes checked — a renamed file never reaches the parser |
| No code execution | Text is read only; embedded JavaScript, macros and actions are ignored, never run |
| No network transmission | Nothing is sent to any external service |
| No persistence | Documents live in memory for one request; nothing is written to disk |
| No sensitive logging | Error messages name the file and problem, never the contents — asserted by a test |
| Path safety | The file name is used only for its extension and for display, never to build a filesystem path |

Uploaded text is treated as **untrusted data** throughout.

---

## 8. The Phase 2 dataset mismatch — measured

Phase 2 recorded a concern that CUAD annotation spans are short fragments while
the application extracts whole clauses. Phase 3 **measured** it by running this
segmenter over 50 real CUAD contracts (8,229 extracted clauses) and comparing
with the 8,097 real CUAD spans.

| Percentile | CUAD spans | Our clauses | Our sentences |
|-----------:|-----------:|------------:|--------------:|
| p10 | 19 | 7 | 3 |
| p25 | 28 | 16 | 9 |
| **p50** | **44** | **37** | **23** |
| p75 | 68 | 82 | 42 |
| p90 | 101 | 134 | 71 |
| **mean** | **55** | **57** | **33** |

### What this actually shows

The Phase 2 concern was **directionally overstated**. At the centre of the
distribution the two granularities match well: mean 57 words versus 55, median
ratio 0.84×. Clause level is the right unit.

The real mismatch is in the **tails**:

| | Our clauses | CUAD spans | Ratio |
|---|---:|---:|---:|
| Under 20 words | **30.2 %** | 11.4 % | 2.6× more |
| Over 120 words | **14.8 %** | 6.3 % | 2.3× more |

Our distribution is *wider at both ends*. We produce short fragments CUAD does
not annotate, and long blocks CUAD would have split.

Sentence-level units are **too fine** (0.52× the CUAD median), so classifying
every sentence would fragment conditions and mismatch the training data.

### Practical strategy for Phase 4

1. **Classify at clause level.** It already matches CUAD's central granularity.
2. **Do not classify at sentence level by default.** It is half the size of the
   training spans.
3. **Handle the short tail (30 %).** Merge units under ~20 words with the
   neighbouring unit inside the same section before classification, or treat
   their predictions as low confidence.
4. **Handle the long tail (15 %).** Classify the `sub_segments` of an over-long
   clause and pool the predictions (max or any) back to the clause. This is
   exactly what the `sub_segments` field exists for.
5. **Evaluate honestly.** Train on CUAD spans, but report the headline score on
   whole contracts passed through *this* segmenter, because that is what the
   deployed application will feed the model.

No model was trained in this phase.

---

## 9. Measured results on a real contract

Source: CUAD v1 `CreditcardscomInc_…_Affiliate Agreement.pdf` (CC BY 4.0).

| Measure | Value |
|---------|------:|
| Pages | 12 |
| Words extracted | 3,985 |
| Clauses extracted | 55 |
| Clauses with a detected heading | 55 / 55 (100 %) |
| Clauses crossing a page break | 7 |
| Pages without a text layer | 0 |
| Running header lines removed | 1 |
| Clause length (median / mean / max) | 39 / 71 / 510 words |

The analyser located **"21 Limitation of Damages"** on page 8 and classified it
as *Liability* — a correct, traceable finding on a real document.

Honest caveat: on this contract the Phase 1 TF-IDF baseline classified 52 of 55
clauses as *Unclassified* and every clause as *Review*. The extraction works;
the **classifier** is the weak link, which is precisely what Phase 4 addresses.

---

## 10. Known limitations

1. **No OCR.** Scanned PDFs are detected and reported, never silently skipped,
   but their text cannot be read.
2. **Long unstructured blocks.** One 510-word unit survived in the real
   contract: a restricted-keyword appendix (`united airlines united air fare
   …`) containing no sentence boundaries, only URLs. There is nothing
   legitimate to split on. An arbitrary word-count chop was deliberately
   **not** added, because it would cut genuine long sentences apart.
3. **Tables are flattened** to `cell | cell` rows. Column relationships are
   lost, so a liability cap stated in a table may lose its row label.
4. **Multi-column PDF layouts** are read with PyMuPDF's reading-order sort,
   which is good but not perfect on complex layouts.
5. **No semantic understanding.** Segmentation is structural. A clause that
   mixes termination and liability in one paragraph stays one unit.
6. **Header detection needs ≥ 3 pages** and a ≥ 60 % repeat rate, so a header
   that varies per page (for example one containing the page number inside a
   sentence) will survive.
7. **Legacy `.doc`** (pre-2007 Word) is not supported; the error message says so.
8. **Encrypted PDFs** are rejected with a clear message.

---

## 11. Relationship to the future NLP model

This phase produces the **input** the Phase 4 model will consume, and the
**evidence** every finding needs.

- `normalized_text` is what gets classified.
- `sub_segments` gives a finer granularity for over-long clauses.
- `section_title` and `parent_section` are additional features — a clause under
  a heading reading *"INDEMNIFICATION"* carries evidence beyond its own words.
- `page_start`, `page_end` and the character offsets make every prediction
  auditable, which matters more in a legal tool than raw accuracy.

Phase 1's TF-IDF classifier and the playbook risk rules are **unchanged** by
this phase. Only the quality and traceability of their input improved.

---

## 12. Reproducing the verification

```bat
:: Full test suite (140 tests)
python -m pytest

:: Phase 3 tests only (69 tests)
python -m pytest tests/test_documents.py -v

:: Launch the application
python -m streamlit run app.py
```

All test documents are fictional and generated in memory by
`tests/document_fixtures.py` — no real or confidential contract is committed to
this repository.
