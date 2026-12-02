"""LegalGuard AI - intelligent legal contract analysis and risk detection.

This package is an **educational prototype**. It flags wording that deviates
from an illustrative review playbook. It does not provide legal advice and its
output is not a legal opinion.

The public entry point is :func:`legalguard.auditor.audit`.
"""

from legalguard.auditor import audit
from legalguard.classifier import classify
from legalguard.config import PLAYBOOK
from legalguard.extraction import extract_pages, split_clauses
from legalguard.risk import assess

__version__ = "0.3.0"

__all__ = [
    "audit",
    "classify",
    "assess",
    "extract_pages",
    "split_clauses",
    "PLAYBOOK",
    "__version__",
]
