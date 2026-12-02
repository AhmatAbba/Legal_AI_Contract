"""Upload validation: check a file before any parser touches it.

Uploaded contracts are **untrusted input**. Three checks run before parsing:

1. **Extension** must be one of the supported formats.
2. **Size** must be within the configured limit, checked before the bytes are
   handed to a parser, so a huge file cannot exhaust memory.
3. **Magic bytes** must match the extension. A file named ``contract.pdf`` that
   is not actually a PDF is rejected rather than fed to the PDF parser.

What this module deliberately does **not** do:

* It never executes anything contained in a document. Only text is read.
  Embedded JavaScript, macros and actions are ignored, never run.
* It never logs document text. Error messages name the file and the problem,
  never the contents.
* It never uploads a document anywhere. All processing is local.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Tuple

from legalguard.config import MAX_UPLOAD_MB, SUPPORTED_FORMATS


class DocumentValidationError(ValueError):
    """Raised when an uploaded file is rejected before parsing.

    The message is safe to show to the user: it describes the problem without
    quoting any document content.

    Subclasses :class:`ValueError` so existing ``except ValueError`` handlers
    continue to catch it.
    """


#: First bytes that identify each supported format.
#: DOCX is a ZIP archive, so it starts with the ZIP signature "PK".
_MAGIC_BYTES = {
    "pdf": (b"%PDF",),
    "docx": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    # TXT has no signature; it is validated by attempting to decode it.
}


def max_upload_bytes() -> int:
    """Return the configured upload limit in bytes.

    The limit comes from :data:`legalguard.config.MAX_UPLOAD_MB` and can be
    overridden with the ``LEGALGUARD_MAX_UPLOAD_MB`` environment variable, so
    a deployment can tighten it without a code change.
    """
    raw = os.environ.get("LEGALGUARD_MAX_UPLOAD_MB")
    megabytes = MAX_UPLOAD_MB

    if raw:
        try:
            parsed = int(raw)
            if parsed > 0:
                megabytes = parsed
        except ValueError:
            # An unreadable value must not crash the app; fall back to default.
            pass

    return megabytes * 1024 * 1024


def detect_format(filename: str) -> str:
    """Return the lower-case extension of ``filename`` without the dot.

    Args:
        filename: The uploaded file name.

    Returns:
        The extension, e.g. ``"pdf"``. Empty string when there is none.
    """
    return Path(filename).suffix.lower().lstrip(".")


def validate_upload(data: bytes, filename: str) -> Tuple[str, Tuple[str, ...]]:
    """Validate an uploaded file and report its format.

    Args:
        data: Raw file bytes.
        filename: Original file name, used for its extension only. The name is
            never used to build a path, so a crafted name such as
            ``"../../etc/passwd"`` cannot escape anywhere.

    Returns:
        A ``(file_format, warnings)`` tuple.

    Raises:
        DocumentValidationError: If the format is unsupported, the file is
            empty, it exceeds the size limit, or its contents do not match its
            extension.

    Example:
        >>> validate_upload(b"%PDF-1.7 ...", "contract.pdf")[0]
        'pdf'
    """
    warnings: list[str] = []
    file_format = detect_format(filename)

    # --- 1. Extension ------------------------------------------------------
    if file_format not in SUPPORTED_FORMATS:
        supported = ", ".join(f".{fmt}" for fmt in SUPPORTED_FORMATS)
        raise DocumentValidationError(
            f"Unsupported file format '.{file_format or '(none)'}'. "
            f"Supported formats are: {supported}."
        )

    # --- 2. Size -----------------------------------------------------------
    if not data:
        raise DocumentValidationError("The uploaded file is empty (0 bytes).")

    limit = max_upload_bytes()
    if len(data) > limit:
        raise DocumentValidationError(
            f"File is {len(data) / 1024 / 1024:.1f} MB, which exceeds the "
            f"{limit / 1024 / 1024:.0f} MB limit."
        )

    # --- 3. Contents must match the extension ------------------------------
    expected = _MAGIC_BYTES.get(file_format)
    if expected and not any(data.startswith(signature) for signature in expected):
        raise DocumentValidationError(
            f"The file is named '.{file_format}' but its contents are not a "
            f"valid {file_format.upper()} file. It may be renamed or corrupted."
        )

    if file_format == "txt":
        # No signature exists, so confirm it is really decodable text.
        try:
            data.decode("utf-8-sig")
        except UnicodeDecodeError:
            warnings.append(
                "The text file is not valid UTF-8. It was decoded with "
                "replacement characters, so some symbols may be wrong."
            )

    return file_format, tuple(warnings)
