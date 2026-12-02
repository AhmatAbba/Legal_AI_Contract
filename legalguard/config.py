"""Central configuration: file paths, tuning constants and the review playbook.

Keeping these values in one module means that tuning the prototype (for example
raising the similarity threshold) never requires editing the analysis logic.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

# --------------------------------------------------------------------------
# Project paths
# --------------------------------------------------------------------------
# config.py lives in <project>/legalguard/, so two .parent hops reach the root.
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

DATA_DIR: Path = PROJECT_ROOT / "data"
SAMPLES_DIR: Path = DATA_DIR / "samples"
UPLOADS_DIR: Path = DATA_DIR / "uploads"

#: Fictional contract shipped with the project for demonstration and testing.
SAMPLE_CONTRACT: Path = SAMPLES_DIR / "sample_contract.txt"


# --------------------------------------------------------------------------
# NLP tuning constants
# --------------------------------------------------------------------------
#: Minimum cosine similarity required to accept a clause-type label.
#: Chosen by hand on the sample contract - it is NOT statistically calibrated.
SIMILARITY_THRESHOLD: float = 0.38

#: Label returned when no reference phrase is similar enough.
UNCLASSIFIED: str = "Unclassified"

#: A text chunk shorter than this (in words) is treated as noise, not a clause.
MIN_CLAUSE_WORDS: int = 5

#: A chunk longer than this is split again into sentences, so that an entire
#: unstructured page is not reported as a single clause.
MAX_CLAUSE_WORDS: int = 90


# --------------------------------------------------------------------------
# Document processing (Phase 3)
# --------------------------------------------------------------------------
#: File formats the uploader accepts. Anything else is rejected before parsing.
SUPPORTED_FORMATS: tuple = ("pdf", "docx", "txt")

#: Maximum accepted upload size. Rejecting oversized files early protects the
#: server from memory exhaustion. Override with the LEGALGUARD_MAX_UPLOAD_MB
#: environment variable.
MAX_UPLOAD_MB: int = 10

#: A page yielding fewer than this many characters is treated as having no
#: usable text layer - the signature of a scanned/image-only page.
MIN_CHARS_PER_TEXT_PAGE: int = 20

#: A line repeated on at least this share of pages is treated as a running
#: header or footer and removed. Requires MIN_PAGES_FOR_HEADER_DETECTION pages.
HEADER_FOOTER_REPEAT_RATIO: float = 0.6

#: Header/footer detection needs enough pages to be reliable.
MIN_PAGES_FOR_HEADER_DETECTION: int = 3

#: Number of lines at the top and bottom of a page examined for headers/footers.
HEADER_FOOTER_LINE_WINDOW: int = 3

#: A detected section longer than this (in words) is divided into smaller
#: analysis units so that one long article is not reported as a single clause.
MAX_SECTION_WORDS: int = 120


# --------------------------------------------------------------------------
# Reference phrases used by the TF-IDF classifier
# --------------------------------------------------------------------------
# These are hand-written examples of how each clause type is typically worded.
# They are a reference set, NOT a benchmark or training dataset, and no
# performance claim can be derived from them.
EXAMPLES: Dict[str, List[str]] = {
    "Termination": [
        "Either party may terminate this agreement with written notice.",
        "The customer may cancel the contract without prior notice.",
        "Termination for convenience requires a notice period.",
        "The supplier may end this agreement immediately without notice.",
    ],
    "Liability": [
        "The total aggregate liability for damages is limited to a fixed amount.",
        "The supplier shall have unlimited liability for all losses.",
        "Limitation of liability shall not exceed fees paid under this agreement.",
        "There is no cap on financial liability for damages.",
    ],
    "Indemnification": [
        "Each party shall indemnify the other for third-party claims caused by its negligence.",
        "The supplier shall indemnify and hold harmless the customer against all claims.",
        "The contractor shall defend and indemnify the client for losses regardless of fault.",
        "Indemnification obligations cover third-party claims arising from breach.",
    ],
}

#: The three target clause categories required by the assignment.
CLAUSE_TYPES: List[str] = list(EXAMPLES)


# --------------------------------------------------------------------------
# The review playbook
# --------------------------------------------------------------------------
# An ILLUSTRATIVE standard that findings are compared against. It takes a
# balanced commercial perspective, is not tied to any jurisdiction and has not
# been approved by a lawyer. "High risk" means "deviates from this example
# rule", never "unlawful".
PLAYBOOK: Dict[str, str] = {
    "Termination": "At least 30 days of notice for ordinary termination; exceptions require review.",
    "Liability": "An explicit financial cap for ordinary liability; exceptions require review.",
    "Indemnification": "Mutual obligations limited to specified third-party claims and fault or breach.",
}

#: Minimum notice period (days) the illustrative playbook expects.
MIN_NOTICE_DAYS: int = 30

#: Risk levels, ordered from most to least severe. Used for sorting/charting.
RISK_LEVELS: List[str] = ["High", "Review", "Low"]
