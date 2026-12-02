"""Helpers that build fictional test documents in memory.

Every document here is **invented for testing**. No real contract and no
confidential text is used anywhere in the test suite.

Files are generated programmatically rather than committed as binaries, so the
repository stays small and the inputs stay readable and reviewable.
"""

from __future__ import annotations

import io
from typing import List, Sequence

import pymupdf

# --------------------------------------------------------------------------
# Fictional contract text
# --------------------------------------------------------------------------
#: A structured contract exercising every heading style the segmenter supports.
STRUCTURED_CONTRACT = """MASTER SERVICES AGREEMENT

This Agreement is made between Nordvale Systems Limited and Harrow Analytics PLC.

ARTICLE VII - INDEMNIFICATION

7.1 General Indemnity
Each party shall indemnify and hold harmless the other party against any
third-party claims arising out of its own negligence or wilful misconduct.

7.2 Procedure
The indemnified party shall give prompt written notice of any claim.

Section 5 - Termination

Either party may terminate this Agreement upon thirty (30) days' written notice.

6.1 Limitation of Liability

The total aggregate liability of the Supplier shall not exceed $1,000,000.50
or 25% of the fees paid, whichever is lower.

(a) This limit does not apply to death or personal injury.
(b) This limit does not apply to fraud.
"""

#: A contract with no numbering or headings at all, to prove the segmenter
#: does not depend on structure existing.
UNSTRUCTURED_CONTRACT = """The supplier may terminate this agreement at any time without prior notice.

The supplier shall have unlimited liability for all losses suffered by the customer.

Each party shall indemnify the other for third-party claims caused by its negligence.

The customer will pay invoices in the agreed currency on the last working day.
"""

#: Text containing values that must survive cleaning unchanged.
PRESERVATION_CONTRACT = """1. Payment Terms

The Customer shall pay $1,000,000.50 within 30 days, plus 25% interest.

2. Exclusions

The Supplier shall not be liable, except for fraud, unless otherwise agreed.
The cap of [*] shall not apply to the matters listed in [***] above.
"""


# --------------------------------------------------------------------------
# Builders
# --------------------------------------------------------------------------
def make_pdf(pages: Sequence[str], font_size: int = 9) -> bytes:
    """Create a text-based PDF with one page per supplied string.

    Args:
        pages: Text for each page.
        font_size: Point size, small enough that the text fits.

    Returns:
        The PDF file as bytes.
    """
    document = pymupdf.open()
    for text in pages:
        page = document.new_page()
        rect = pymupdf.Rect(50, 50, 545, 790)
        page.insert_textbox(rect, text, fontsize=font_size, fontname="helv")
    data = document.tobytes()
    document.close()
    return data


def make_scanned_pdf(page_count: int = 1) -> bytes:
    """Create a PDF whose pages hold an image and no text layer.

    This imitates a scanned contract: the pages look fine to a human but
    yield no characters, which is exactly what the pipeline must detect.

    Args:
        page_count: How many image-only pages to create.

    Returns:
        The PDF file as bytes.
    """
    document = pymupdf.open()
    # A small grey bitmap stands in for a scan.
    pixmap = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 120, 120), False)
    pixmap.clear_with(128)
    image_bytes = pixmap.tobytes("png")

    for _ in range(page_count):
        page = document.new_page()
        page.insert_image(pymupdf.Rect(80, 80, 500, 500), stream=image_bytes)

    data = document.tobytes()
    document.close()
    return data


def make_pdf_with_running_header(page_count: int = 4) -> bytes:
    """Create a multi-page PDF with the same header and footer on every page."""
    pages: List[str] = []
    for number in range(1, page_count + 1):
        pages.append(
            "NORDVALE SYSTEMS - CONFIDENTIAL\n"
            f"{number}. Clause number {number} states that the supplier shall "
            "deliver the services with reasonable skill and care at all times.\n"
            "Page " + str(number) + " of " + str(page_count)
        )
    return make_pdf(pages)


def make_docx(paragraphs: Sequence[str], headings: Sequence[str] = ()) -> bytes:
    """Create a DOCX file from paragraphs, optionally marking some as headings.

    Args:
        paragraphs: Paragraph texts, in order.
        headings: Texts that should use a Heading style.

    Returns:
        The DOCX file as bytes.
    """
    import docx

    document = docx.Document()
    heading_set = set(headings)

    for text in paragraphs:
        if text in heading_set:
            document.add_heading(text, level=1)
        else:
            document.add_paragraph(text)

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_docx_with_table() -> bytes:
    """Create a DOCX containing both paragraphs and a table."""
    import docx

    document = docx.Document()
    document.add_heading("Liability", level=1)
    document.add_paragraph(
        "The total aggregate liability shall not exceed $500,000 in any year."
    )

    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Notice period"
    table.cell(0, 1).text = "Thirty (30) days written notice to either party"
    table.cell(1, 0).text = "Liability cap"
    table.cell(1, 1).text = "Five hundred thousand dollars per contract year"

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_txt(text: str) -> bytes:
    """Encode text as UTF-8 bytes."""
    return text.encode("utf-8")


def make_cross_page_pdf() -> bytes:
    """Create a two-page PDF where one clause continues across the break.

    Page 1 ends mid-sentence and page 2 completes it, which is the situation
    that produced broken fragments before Phase 3.
    """
    page_one = (
        "1. Termination\n"
        "Either party may terminate this Agreement upon thirty (30) days "
        "written notice to the other party, provided that such notice is"
    )
    page_two = (
        "delivered in accordance with the notice provisions set out in "
        "Schedule 2 and is not withdrawn before the expiry of the notice period."
    )
    return make_pdf([page_one, page_two])
