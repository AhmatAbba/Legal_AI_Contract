"""Tests for the Phase 3 document extraction and segmentation pipeline.

Every test document is fictional and generated in memory by
``tests/document_fixtures.py`` - no real or confidential contract is used.

Run with:  python -m pytest tests/test_documents.py -v
"""

from __future__ import annotations

import pytest

from document_fixtures import (
    PRESERVATION_CONTRACT,
    STRUCTURED_CONTRACT,
    UNSTRUCTURED_CONTRACT,
    make_cross_page_pdf,
    make_docx,
    make_docx_with_table,
    make_pdf,
    make_pdf_with_running_header,
    make_scanned_pdf,
    make_txt,
)
from legalguard.auditor import audit_document
from legalguard.documents import process_document
from legalguard.documents.cleaning import (
    detect_repeated_lines,
    is_page_number_line,
    join_hyphenated_linebreaks,
    normalise_whitespace,
    remove_artefacts,
    tidy_lines,
)
from legalguard.documents.models import ExtractedClause
from legalguard.documents.readers import (
    DocumentExtractionError,
    page_has_text_layer,
    read_docx,
    read_pdf,
    read_txt,
)
from legalguard.documents.segmentation import (
    detect_heading,
    segment_document,
    split_sentences,
)
from legalguard.documents.validation import (
    DocumentValidationError,
    detect_format,
    validate_upload,
)


# ==========================================================================
# Upload validation
# ==========================================================================
def test_detect_format_reads_the_extension() -> None:
    assert detect_format("Contract Final.PDF") == "pdf"
    assert detect_format("no_extension") == ""


def test_validate_accepts_a_real_pdf() -> None:
    file_format, warnings = validate_upload(make_pdf(["Hello world clause text here."]), "a.pdf")
    assert file_format == "pdf"
    assert warnings == ()


def test_validate_accepts_docx_and_txt() -> None:
    assert validate_upload(make_docx(["Some clause text in here."]), "a.docx")[0] == "docx"
    assert validate_upload(make_txt("Some clause text."), "a.txt")[0] == "txt"


def test_validate_rejects_unsupported_format() -> None:
    with pytest.raises(DocumentValidationError, match="Unsupported file format"):
        validate_upload(b"MZ\x90\x00", "malware.exe")


def test_validate_rejects_empty_file() -> None:
    with pytest.raises(DocumentValidationError, match="empty"):
        validate_upload(b"", "empty.pdf")


def test_validate_rejects_oversized_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """The size limit must be configurable and enforced before parsing."""
    monkeypatch.setenv("LEGALGUARD_MAX_UPLOAD_MB", "1")
    oversized = b"%PDF" + b"x" * (2 * 1024 * 1024)
    with pytest.raises(DocumentValidationError, match="exceeds"):
        validate_upload(oversized, "big.pdf")


def test_validate_rejects_content_that_contradicts_the_extension() -> None:
    """A renamed file must not reach the PDF parser."""
    with pytest.raises(DocumentValidationError, match="not a valid PDF"):
        validate_upload(b"This is actually plain text, not a PDF.", "fake.pdf")


def test_validation_error_does_not_leak_document_text() -> None:
    secret = b"CONFIDENTIAL merger terms for Project Falcon"
    with pytest.raises(DocumentValidationError) as info:
        validate_upload(secret, "leak.pdf")
    assert "Falcon" not in str(info.value)


# ==========================================================================
# Readers
# ==========================================================================
def test_read_pdf_returns_one_entry_per_page() -> None:
    raw = read_pdf(make_pdf(["First page clause.", "Second page clause.", "Third."]))
    assert raw.page_count == 3
    assert len(raw.page_texts) == 3
    assert "First page" in raw.page_texts[0]
    assert "Second page" in raw.page_texts[1]


def test_read_pdf_rejects_a_corrupted_file() -> None:
    with pytest.raises(DocumentExtractionError, match="could not be opened"):
        read_pdf(b"%PDF-1.4 but the rest is nonsense" + b"\x00" * 50)


def test_read_docx_reports_no_page_count() -> None:
    """DOCX does not store page boundaries, so none may be invented."""
    raw = read_docx(make_docx(["A clause with sufficient words to count."]))
    assert raw.page_count is None


def test_read_docx_records_heading_styles() -> None:
    raw = read_docx(make_docx(["Termination", "Body text here for the clause."],
                              headings=["Termination"]))
    assert "Termination" in raw.heading_lines


def test_read_txt_reports_no_page_count() -> None:
    raw = read_txt(make_txt("Plain text contract clause."))
    assert raw.page_count is None
    assert "Plain text" in raw.page_texts[0]


def test_read_txt_survives_invalid_utf8() -> None:
    raw = read_txt(b"Valid text \xff\xfe then broken bytes")
    assert raw.page_texts[0]
    assert raw.warnings


def test_page_has_text_layer() -> None:
    assert page_has_text_layer("A sentence long enough to be real text.")
    assert not page_has_text_layer("   ")


# ==========================================================================
# Cleaning
# ==========================================================================
def test_hyphenated_word_is_rejoined() -> None:
    assert join_hyphenated_linebreaks("indemnifi-\ncation") == "indemnification"


def test_hyphenated_proper_noun_keeps_its_hyphen() -> None:
    assert join_hyphenated_linebreaks("Non-\nCompete") == "Non-Compete"


def test_hyphenated_number_keeps_its_hyphen() -> None:
    assert join_hyphenated_linebreaks("30-\nday") == "30-day"


def test_artefacts_are_removed_but_redactions_survive() -> None:
    cleaned = remove_artefacts("Cap of [***] <PAGE> applies ------ here.")
    assert "[***]" in cleaned
    assert "<PAGE>" not in cleaned
    assert "------" not in cleaned


def test_normalise_whitespace_produces_one_line() -> None:
    assert normalise_whitespace("Liability shall\n not exceed  $1,000,000.") == (
        "Liability shall not exceed $1,000,000."
    )


def test_tidy_lines_keeps_paragraph_breaks() -> None:
    assert tidy_lines("A line\n\n\n\nAnother line") == "A line\n\nAnother line"


def test_page_number_lines_are_recognised() -> None:
    for line in ("7", "- 7 -", "Page 7", "Page 7 of 21"):
        assert is_page_number_line(line), line
    assert not is_page_number_line("7. Termination of the Agreement")


def test_repeated_header_detection_needs_enough_pages() -> None:
    """With only two pages a repeated line is more likely to be real content."""
    pages = ["HEADER\nbody one", "HEADER\nbody two"]
    assert detect_repeated_lines(pages) == set()


def test_repeated_header_is_detected_across_many_pages() -> None:
    pages = [f"ACME CONFIDENTIAL\nClause {n} body text." for n in range(5)]
    assert "ACME CONFIDENTIAL" in detect_repeated_lines(pages)


# ==========================================================================
# Heading detection
# ==========================================================================
@pytest.mark.parametrize(
    ("line", "number", "title"),
    [
        ("ARTICLE VII - INDEMNIFICATION", "VII", "INDEMNIFICATION"),
        ("Section 5 - Termination", "5", "Termination"),
        ("6.1 Limitation of Liability", "6.1", "Limitation of Liability"),
        ("1. Termination", "1", "Termination"),
        ("SCHEDULE 2 - Charges", "2", "Charges"),
    ],
)
def test_headings_are_detected(line: str, number: str, title: str) -> None:
    heading = detect_heading(line)
    assert heading is not None, line
    assert heading.number == number
    assert heading.title == title


def test_lettered_subclause_is_a_heading_without_a_title() -> None:
    heading = detect_heading("(a) This limit does not apply to fraud.")
    assert heading is not None
    assert heading.number == "(a)"
    assert heading.title is None  # the text is the body, not a title


def test_allcaps_line_is_a_heading() -> None:
    heading = detect_heading("INDEMNIFICATION")
    assert heading is not None and heading.title == "INDEMNIFICATION"


def test_ordinary_sentence_is_not_a_heading() -> None:
    """A sentence starting with a number must not be mistaken for a heading."""
    assert detect_heading("30 days written notice is required.") is None
    assert detect_heading("2.5 million dollars shall be paid on completion.") is None
    assert detect_heading("The supplier shall indemnify the customer.") is None


def test_known_headings_from_the_file_format_are_honoured() -> None:
    assert detect_heading("Termination") is None
    heading = detect_heading("Termination", known_headings={"Termination"})
    assert heading is not None and heading.title == "Termination"


# ==========================================================================
# Sentence splitting - conditions must stay intact
# ==========================================================================
def test_sentences_are_split() -> None:
    assert len(split_sentences("First sentence here. Second sentence here.")) == 2


def test_condition_is_not_split_from_its_sentence() -> None:
    """'Provided that ...' qualifies the previous sentence and must stay with it."""
    assert len(split_sentences("Pay within 30 days. Provided that notice is given.")) == 1


@pytest.mark.parametrize("text", [
    "The claim under No. 5 is barred. The rest survives.",
    "Nordvale Systems Inc. shall indemnify the client. The cap applies.",
])
def test_abbreviations_do_not_end_a_sentence(text: str) -> None:
    assert len(split_sentences(text)) == 2


def test_split_sentences_handles_empty_input() -> None:
    assert split_sentences("   ") == []


# ==========================================================================
# Segmentation
# ==========================================================================
def test_structured_contract_is_segmented_with_headings() -> None:
    clauses = segment_document(STRUCTURED_CONTRACT)
    numbers = {c.section_number for c in clauses}
    assert {"7.1", "7.2", "5", "6.1"}.issubset(numbers)


def test_segmentation_records_parent_sections() -> None:
    clauses = segment_document(STRUCTURED_CONTRACT)
    child = next(c for c in clauses if c.section_number == "7.1")
    assert child.parent_section is not None
    assert "INDEMNIFICATION" in child.parent_section


def test_unstructured_contract_still_segments_into_paragraphs() -> None:
    """Segmentation must not depend on headings existing."""
    clauses = segment_document(UNSTRUCTURED_CONTRACT)
    assert len(clauses) == 4


def test_segmentation_of_empty_text() -> None:
    assert segment_document("") == []
    assert segment_document("   \n\n  ") == []


def test_offsets_point_at_the_real_text() -> None:
    clauses = segment_document(STRUCTURED_CONTRACT)
    for clause in clauses:
        snippet = STRUCTURED_CONTRACT[clause.char_start:clause.char_end]
        assert snippet.strip()


# ==========================================================================
# End-to-end: PDF
# ==========================================================================
def test_pdf_extraction_reports_pages_and_clauses() -> None:
    document = process_document(make_pdf([STRUCTURED_CONTRACT]), "structured.pdf")
    assert document.file_format == "pdf"
    assert document.page_count == 1
    assert document.clause_count > 3
    assert document.has_text_layer


def test_multipage_pdf_preserves_page_numbers() -> None:
    pages = [
        "1. Termination\nEither party may terminate on thirty days written notice.",
        "2. Liability\nThe supplier shall have unlimited liability for all losses.",
        "3. Payment\nThe customer shall pay all invoices within sixty days of receipt.",
    ]
    document = process_document(make_pdf(pages), "multi.pdf")
    assert document.page_count == 3

    found = {clause.page_start for clause in document.clauses}
    assert found == {1, 2, 3}


def test_each_clause_is_traceable_to_its_source() -> None:
    document = process_document(make_pdf([STRUCTURED_CONTRACT]), "trace.pdf")
    for clause in document.clauses:
        assert clause.document_name == "trace.pdf"
        assert clause.character_end > clause.character_start
        # Offsets must select exactly the stored original text.
        assert document.full_text[clause.character_start:clause.character_end] == clause.original_text


def test_running_headers_and_footers_are_removed() -> None:
    document = process_document(make_pdf_with_running_header(4), "header.pdf")
    assert "CONFIDENTIAL" not in document.full_text
    assert "Page 2 of 4" not in document.full_text
    assert document.clause_count == 4


def test_single_page_clauses_are_not_reported_as_spanning_pages() -> None:
    document = process_document(make_pdf_with_running_header(4), "header.pdf")
    assert document.cross_page_clauses == []


# ==========================================================================
# Cross-page clauses - the Phase 1 limitation this phase fixes
# ==========================================================================
def test_clause_crossing_a_page_break_stays_in_one_piece() -> None:
    document = process_document(make_cross_page_pdf(), "cross.pdf")

    spanning = document.cross_page_clauses
    assert len(spanning) == 1

    clause = spanning[0]
    assert clause.page_start == 1
    assert clause.page_end == 2
    assert clause.page_label == "1-2"
    # Both halves of the sentence must be present in the same clause.
    assert "thirty (30) days" in clause.normalized_text
    assert "not withdrawn" in clause.normalized_text


def test_cross_page_clause_carries_a_warning() -> None:
    document = process_document(make_cross_page_pdf(), "cross.pdf")
    clause = document.cross_page_clauses[0]
    assert any("page break" in w for w in clause.extraction_warnings)


# ==========================================================================
# Scanned PDF detection
# ==========================================================================
def test_scanned_pdf_is_detected_and_warned_about() -> None:
    document = process_document(make_scanned_pdf(2), "scan.pdf")
    assert document.has_text_layer is False
    assert document.clause_count == 0
    assert document.empty_pages == [1, 2]
    assert any("scanned" in w.lower() for w in document.warnings)
    assert any("OCR" in w for w in document.warnings)


def test_scanned_pdf_does_not_crash() -> None:
    """Failure must be reported, never raised as an unhandled exception."""
    document = process_document(make_scanned_pdf(1), "scan.pdf")
    assert isinstance(document.warnings, list)


# ==========================================================================
# End-to-end: DOCX and TXT
# ==========================================================================
def test_docx_extraction_never_invents_page_numbers() -> None:
    document = process_document(
        make_docx([
            "Termination",
            "Either party may terminate this Agreement on 30 days written notice.",
        ], headings=["Termination"]),
        "contract.docx",
    )
    assert document.page_count is None
    assert document.clause_count >= 1
    for clause in document.clauses:
        assert clause.page_start is None
        assert clause.page_label == "n/a"


def test_docx_heading_style_becomes_a_section_title() -> None:
    document = process_document(
        make_docx([
            "Termination",
            "Either party may terminate this Agreement on 30 days written notice.",
        ], headings=["Termination"]),
        "contract.docx",
    )
    assert any(clause.section_title == "Termination" for clause in document.clauses)


def test_docx_table_content_is_extracted() -> None:
    document = process_document(make_docx_with_table(), "table.docx")
    assert "Thirty (30) days written notice" in document.full_text
    assert "$500,000" in document.full_text


def test_txt_extraction_works_and_has_no_pages() -> None:
    document = process_document(make_txt(UNSTRUCTURED_CONTRACT), "plain.txt")
    assert document.file_format == "txt"
    assert document.page_count is None
    assert document.clause_count == 4


def test_empty_text_document_is_handled_gracefully() -> None:
    document = process_document(make_txt("   \n\n  "), "empty.txt")
    assert document.has_text_layer is False
    assert document.clause_count == 0
    assert document.warnings


# ==========================================================================
# Invalid input
# ==========================================================================
def test_invalid_file_raises_a_clear_error() -> None:
    with pytest.raises(DocumentValidationError):
        process_document(b"not a pdf at all", "broken.pdf")


def test_corrupted_pdf_raises_an_extraction_error() -> None:
    corrupted = b"%PDF-1.5\n" + b"\x00\x01\x02" * 100
    with pytest.raises(DocumentExtractionError):
        process_document(corrupted, "corrupt.pdf")


def test_unsupported_format_is_rejected() -> None:
    with pytest.raises(DocumentValidationError, match="Unsupported"):
        process_document(b"\x00\x01", "contract.doc")


# ==========================================================================
# Preservation of legally meaningful content
# ==========================================================================
def test_monetary_amounts_and_percentages_survive_extraction() -> None:
    document = process_document(make_txt(PRESERVATION_CONTRACT), "money.txt")
    assert "$1,000,000.50" in document.full_text
    assert "25%" in document.full_text
    assert "30 days" in document.full_text


def test_negation_and_conditions_survive_extraction() -> None:
    document = process_document(make_txt(PRESERVATION_CONTRACT), "negation.txt")
    text = document.full_text
    for word in ("shall not", "except", "unless"):
        assert word in text, word


def test_redacted_placeholders_survive_and_are_flagged() -> None:
    document = process_document(make_txt(PRESERVATION_CONTRACT), "redacted.txt")
    assert "[*]" in document.full_text
    assert "[***]" in document.full_text

    flagged = [c for c in document.clauses if any("redacted" in w for w in c.extraction_warnings)]
    assert flagged, "a clause containing [*] should carry a redaction warning"


def test_section_numbering_is_preserved() -> None:
    document = process_document(make_txt(PRESERVATION_CONTRACT), "numbers.txt")
    numbers = {clause.section_number for clause in document.clauses}
    assert "1" in numbers and "2" in numbers


# ==========================================================================
# Model helpers
# ==========================================================================
def test_clause_page_label_variants() -> None:
    def build(page_start, page_end):
        return ExtractedClause(
            clause_id="C0001", section_number=None, section_title=None,
            original_text="x", normalized_text="x",
            page_start=page_start, page_end=page_end,
            document_name="d", character_start=0, character_end=1,
        )

    assert build(3, 3).page_label == "3"
    assert build(3, 4).page_label == "3-4"
    assert build(None, None).page_label == "n/a"
    assert build(3, 4).spans_pages is True
    assert build(3, 3).spans_pages is False


def test_clause_heading_falls_back_when_nothing_detected() -> None:
    clause = ExtractedClause(
        clause_id="C0001", section_number=None, section_title=None,
        original_text="x", normalized_text="x y z",
        page_start=None, page_end=None,
        document_name="d", character_start=0, character_end=1,
    )
    assert clause.heading == "(no heading detected)"
    assert clause.word_count == 3


def test_sub_segments_are_recorded_for_phase_4() -> None:
    """Finer units are kept so Phase 4 can classify at CUAD span granularity."""
    document = process_document(make_pdf([STRUCTURED_CONTRACT]), "sub.pdf")
    assert any(len(clause.sub_segments) >= 1 for clause in document.clauses)


# ==========================================================================
# Integration with the existing analysis (must stay working)
# ==========================================================================
def test_audit_document_produces_findings_with_traceability() -> None:
    document = process_document(make_txt(UNSTRUCTURED_CONTRACT), "plain.txt")
    findings = audit_document(document)

    assert len(findings) == document.clause_count
    for finding in findings:
        assert finding["Clause ID"].startswith("C")
        assert finding["Risk"] in {"High", "Review", "Low"}
        assert finding["Reason"]


def test_audit_document_still_detects_the_known_risks() -> None:
    """The Phase 1 risk rules must behave identically on the new pipeline."""
    document = process_document(make_txt(UNSTRUCTURED_CONTRACT), "plain.txt")
    findings = audit_document(document)
    pairs = [(f["Clause type"], f["Risk"]) for f in findings]

    assert ("Termination", "High") in pairs
    assert ("Liability", "High") in pairs
    assert ("Indemnification", "Low") in pairs
