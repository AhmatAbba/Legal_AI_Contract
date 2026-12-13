"""
LegalGuard AI - Hybrid NLP inference engine.

Combines machine learning predictions with linguistic
indemnification indicators and uncertainty handling.
"""

import re
from pathlib import Path
from functools import lru_cache

import joblib


ROOT = Path(__file__).resolve().parents[1]

MODEL_PATH = ROOT / "models" / "baseline_model.joblib"

# Provisional threshold; requires validation-based tuning.
CONFIDENCE_THRESHOLD = 0.60


@lru_cache(maxsize=1)
def load_model():
    """Load the locally trained classification model."""

    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Trained model not found: {MODEL_PATH}"
        )

    return joblib.load(MODEL_PATH)


INDEMNIFICATION_PATTERNS = [
    r"\bindemn\w*\b",
    r"\bhold\b[^.;\n]{0,70}\bharmless\b",
    r"\bduty to defend\b",
    r"\bdefend and reimburse\b",
]


def detect_indemnification(text):
    """Find potential indemnification indicators."""

    evidence = []

    for pattern in INDEMNIFICATION_PATTERNS:
        matches = re.findall(
            pattern,
            text,
            flags=re.IGNORECASE
        )

        evidence.extend(matches)

    return list(dict.fromkeys(evidence))


def classify_clause(text):
    """Classify a clause and identify review requirements."""

    if not isinstance(text, str) or not text.strip():
        return {
            "category": "Unclassified",
            "confidence": 0.0,
            "requires_review": True,
            "reason": "Empty clause text.",
            "indemnification_candidate": False,
            "evidence": []
        }

    model = load_model()

    probabilities = model.predict_proba([text])[0]

    ranked = sorted(
        zip(model.classes_, probabilities),
        key=lambda item: item[1],
        reverse=True
    )

    predicted_label, score = ranked[0]

    predicted_label = str(predicted_label).lower()
    score = float(score)

    evidence = detect_indemnification(text)

    candidate = bool(evidence)

    reasons = []

    if score < CONFIDENCE_THRESHOLD:
        reasons.append("Low classification confidence.")

    if candidate:
        reasons.append(
            "Potential indemnification language detected."
        )

    if predicted_label == "indemnification":
        reasons.append(
            "Indemnification prediction requires verification."
        )

    category = predicted_label.title()

    if score < CONFIDENCE_THRESHOLD:
        category = "Uncertain"

    return {
        "category": category,
        "model_prediction": predicted_label.title(),
        "confidence": round(score * 100, 2),
        "alternative_category": str(ranked[1][0]).title(),
        "alternative_score": round(
            float(ranked[1][1]) * 100, 2
        ),
        "requires_review": bool(reasons),
        "reason": " ".join(reasons) or "No review flag.",
        "indemnification_candidate": candidate,
        "evidence": evidence,
        "model": "TF-IDF + Logistic Regression"
    }


if __name__ == "__main__":

    examples = [
        "Either party may terminate this agreement "
        "upon thirty days written notice.",

        "The supplier shall indemnify the customer "
        "against third-party claims.",

        "Neither party shall be liable for "
        "indirect or consequential damages.",

        "Payment shall be made within thirty days.",

        "The contractor agrees to hold the client "
        "harmless against specified losses.",

        "The agreement shall remain confidential.",

        ""
    ]

    print("=" * 60)
    print("LEGALGUARD AI - HYBRID NLP ENGINE")
    print("=" * 60)

    for text in examples:

        result = classify_clause(text)

        print("\nClause:", text or "[Empty text]")

        for key, value in result.items():
            print(f"{key}: {value}")

    print("\nINFERENCE DEMONSTRATION COMPLETED!")