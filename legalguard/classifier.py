"""Clause-type classification using TF-IDF and cosine similarity.

How it works, in plain English:

1. Every hand-written reference phrase in :data:`~legalguard.config.EXAMPLES`
   is converted into a vector of word/word-pair weights (TF-IDF).
2. An incoming clause is converted using the *same* vocabulary.
3. Cosine similarity measures the angle between the clause vector and each
   reference vector - 1.0 means identical wording, 0.0 means nothing in common.
4. The closest reference wins, unless its score is below
   :data:`~legalguard.config.SIMILARITY_THRESHOLD`, in which case the clause is
   reported as ``"Unclassified"`` and routed to manual review.

The returned similarity is a **text-matching score, not a probability** and not
a calibrated confidence.

This module is deliberately isolated so that a Phase 4 upgrade to Sentence
Transformers / LegalBERT only has to replace :func:`classify`.
"""

from __future__ import annotations

from typing import List, Tuple

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from legalguard.config import EXAMPLES, SIMILARITY_THRESHOLD, UNCLASSIFIED

# Flattened reference phrases and the clause type each one belongs to.
# Both lists share the same ordering, so LABELS[i] describes _REFERENCE row i.
LABELS: List[str] = [label for label, examples in EXAMPLES.items() for _ in examples]
_PHRASES: List[str] = [phrase for examples in EXAMPLES.values() for phrase in examples]

# Fitted once at import time: the reference set never changes while running.
# ngram_range=(1, 2) keeps two-word phrases such as "without notice" meaningful.
# strip_accents="unicode" normalises accented characters.
VECTORIZER = TfidfVectorizer(ngram_range=(1, 2), strip_accents="unicode")
REFERENCE = VECTORIZER.fit_transform(_PHRASES)


def classify(text: str) -> Tuple[str, float]:
    """Decide which contract clause category a piece of text belongs to.

    Args:
        text: A single clause or sentence.

    Returns:
        A ``(label, similarity)`` tuple. ``label`` is one of ``"Termination"``,
        ``"Liability"``, ``"Indemnification"`` or ``"Unclassified"``.
        ``similarity`` is the best cosine similarity found, in ``[0.0, 1.0]``.

    Example:
        >>> label, score = classify("Either party may terminate with notice.")
        >>> label
        'Termination'
    """
    scores = cosine_similarity(VECTORIZER.transform([text]), REFERENCE)[0]
    best_index = int(scores.argmax())
    best_score = float(scores[best_index])

    if best_score < SIMILARITY_THRESHOLD:
        return UNCLASSIFIED, best_score
    return LABELS[best_index], best_score
