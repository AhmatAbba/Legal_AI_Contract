"""Document extraction and intelligent clause segmentation (Phase 3).

Supports PDF, DOCX and TXT. Produces structured, traceable clauses::

    from legalguard.documents import process_document

    document = process_document(file_bytes, "contract.pdf")
    for clause in document.clauses:
        print(clause.clause_id, clause.page_label, clause.heading)

See ``docs/document_processing.md`` for the methodology and limitations.
"""

from legalguard.documents.models import ExtractedClause, ExtractedDocument, PageText
from legalguard.documents.pipeline import process_document
from legalguard.documents.readers import DocumentExtractionError
from legalguard.documents.segmentation import detect_heading, segment_document, split_sentences
from legalguard.documents.validation import DocumentValidationError, validate_upload

__all__ = [
    "process_document",
    "ExtractedDocument",
    "ExtractedClause",
    "PageText",
    "DocumentValidationError",
    "DocumentExtractionError",
    "validate_upload",
    "segment_document",
    "split_sentences",
    "detect_heading",
]
