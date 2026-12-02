"""Download and parse the Contract Understanding Atticus Dataset (CUAD v1).

Source
------
Official project page : https://www.atticusprojectai.org/cuad
Dataset repository    : https://huggingface.co/datasets/theatticusproject/cuad
Licence               : CC BY 4.0 (attribution required)

File format
-----------
``CUAD_v1.json`` uses the SQuAD question-answering layout::

    {"version": ..., "data": [
        {"title": "<contract name>",
         "paragraphs": [{"context": "<full contract text>",
                         "qas": [{"id": "<title>__<Category>",
                                  "question": "...",
                                  "is_impossible": false,
                                  "answers": [{"text": ..., "answer_start": ...}]}]}]}]}

Each ``answer`` is a lawyer-highlighted span of the contract. Those spans are
exactly what we want: real clause text with a traceable source.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import requests

#: Direct download URL for the annotation file (official HuggingFace mirror).
CUAD_JSON_URL = (
    "https://huggingface.co/datasets/theatticusproject/cuad"
    "/resolve/main/CUAD_v1/CUAD_v1.json"
)

#: Expected file size in bytes, used as a basic integrity check.
CUAD_JSON_SIZE_BYTES = 40_128_638

#: Human-readable licence string recorded in the processed dataset.
CUAD_LICENCE = "CC BY 4.0"

#: Value written to the ``source`` column for every real CUAD record.
CUAD_SOURCE = "CUAD_v1"


def download_cuad(
    destination: Path, url: str = CUAD_JSON_URL, force: bool = False
) -> Path:
    """Download ``CUAD_v1.json`` unless it is already present.

    Args:
        destination: Where to save the file, e.g. ``data/raw/CUAD_v1.json``.
        url: Download URL. Defaults to the official HuggingFace mirror.
        force: Re-download even if the file already exists.

    Returns:
        The path to the downloaded file.

    Raises:
        requests.HTTPError: If the server returns an error status.

    Note:
        The file is ~40 MB. It is streamed to disk rather than held in memory,
        and it is deliberately kept out of Git (see ``.gitignore``).
    """
    destination.parent.mkdir(parents=True, exist_ok=True)

    if destination.exists() and not force:
        print(f"[cuad] Already downloaded: {destination} "
              f"({destination.stat().st_size:,} bytes)")
        return destination

    print(f"[cuad] Downloading {url}")
    with requests.get(url, stream=True, timeout=300) as response:
        response.raise_for_status()
        with destination.open("wb") as handle:
            for block in response.iter_content(chunk_size=1 << 20):
                handle.write(block)

    size = destination.stat().st_size
    print(f"[cuad] Saved {destination} ({size:,} bytes)")
    if size != CUAD_JSON_SIZE_BYTES:
        # A warning, not an error: Atticus could legitimately republish the file.
        print(f"[cuad] WARNING: expected {CUAD_JSON_SIZE_BYTES:,} bytes. "
              "The upstream file may have changed - verify before using.")
    return destination


def load_cuad(path: Path) -> Dict[str, Any]:
    """Load the CUAD JSON file from disk.

    Args:
        path: Path to ``CUAD_v1.json``.

    Returns:
        The parsed JSON object.

    Raises:
        FileNotFoundError: If the file has not been downloaded yet.
    """
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Run: python scripts/prepare_dataset.py --download"
        )
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def iter_annotations(cuad: Dict[str, Any]) -> Iterator[Dict[str, Any]]:
    """Yield every lawyer-highlighted span in the dataset, one at a time.

    Args:
        cuad: The parsed CUAD JSON object.

    Yields:
        A dictionary per annotated span with these keys:

        ``contract_id``
            The contract title, used to keep clauses from the same contract
            together when splitting the data.
        ``cuad_category``
            The original CUAD label, e.g. ``"Cap On Liability"``.
        ``clause_text``
            The raw highlighted text, exactly as annotated.
        ``answer_start``
            Character offset of the span inside the full contract, so every
            record stays traceable back to its source.

    Note:
        Questions marked ``is_impossible`` (the category is absent from that
        contract) carry no answers and are skipped. They are counted separately
        by :func:`count_questions`.
    """
    for contract in cuad.get("data", []):
        contract_id = contract.get("title", "").strip()

        for paragraph in contract.get("paragraphs", []):
            for qa in paragraph.get("qas", []):
                # The id is "<contract title>__<Category>"; take the category.
                cuad_category = qa.get("id", "").split("__")[-1].strip()

                for answer in qa.get("answers", []):
                    text = answer.get("text", "")
                    if not text.strip():
                        continue  # Empty highlight: nothing to learn from.

                    yield {
                        "contract_id": contract_id,
                        "cuad_category": cuad_category,
                        "clause_text": text,
                        "answer_start": answer.get("answer_start"),
                    }


def count_questions(cuad: Dict[str, Any]) -> Dict[str, int]:
    """Count raw dataset facts, for honest reporting in the documentation.

    Args:
        cuad: The parsed CUAD JSON object.

    Returns:
        Counts of contracts, questions, unanswered questions and answer spans.
    """
    contracts = 0
    questions = 0
    impossible = 0
    answers = 0

    for contract in cuad.get("data", []):
        contracts += 1
        for paragraph in contract.get("paragraphs", []):
            for qa in paragraph.get("qas", []):
                questions += 1
                if qa.get("is_impossible"):
                    impossible += 1
                answers += len(qa.get("answers", []))

    return {
        "contracts": contracts,
        "questions": questions,
        "unanswered_questions": impossible,
        "answer_spans": answers,
    }


def list_categories(cuad: Dict[str, Any]) -> List[str]:
    """Return every distinct CUAD category name found in the file, sorted."""
    categories = {
        qa.get("id", "").split("__")[-1].strip()
        for contract in cuad.get("data", [])
        for paragraph in contract.get("paragraphs", [])
        for qa in paragraph.get("qas", [])
    }
    categories.discard("")
    return sorted(categories)
