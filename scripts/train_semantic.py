from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sentence_transformers import SentenceTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    classification_report,
    accuracy_score,
    f1_score
)

# Project paths
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
MODELS = ROOT / "models"

MODELS.mkdir(exist_ok=True)

CATEGORIES = ["termination", "liability", "other"]

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

print("=" * 55)
print("LEGALGUARD AI - SEMANTIC MODEL TRAINING")
print("=" * 55)

# Load datasets
train = pd.read_csv(DATA / "train.csv")
val = pd.read_csv(DATA / "val.csv")

synthetic = pd.read_csv(
    DATA / "synthetic_indemnification.csv"
)

splits = synthetic["split"].astype(str).str.lower()

synthetic_train = synthetic[splits == "train"]
synthetic_val = synthetic[
    splits.isin(["val", "validation"])
]

train = pd.concat(
    [train, synthetic_train],
    ignore_index=True
)

def prepare(df):
    texts = df["clause_text"].fillna("").astype(str).tolist()
    labels = (
        df["clause_type"]
        .astype(str)
        .str.strip()
        .str.lower()
    )
    return texts, labels

X_train, y_train = prepare(train)
X_val, y_val = prepare(val)
X_syn, y_syn = prepare(synthetic_val)

# Verify validation text is not present in training
def normalized(text):
    return " ".join(text.lower().split())

train_texts = {normalized(t) for t in X_train}
validation_texts = {
    normalized(t) for t in X_val + X_syn
}

if train_texts & validation_texts:
    raise ValueError("Data leakage detected!")

print("Training examples:", len(X_train))
print("Validation examples:", len(X_val))

# Load pretrained transformer
print("\nLoading MiniLM transformer...")

encoder = SentenceTransformer(
    MODEL_NAME,
    device="cpu"
)

# Handle long clauses using overlapping token chunks
def encode_texts(texts):
    chunks = []
    groups = []

    for text in texts:
        tokens = encoder.tokenizer.encode(
            text,
            add_special_tokens=False
        )

        start = len(chunks)

        if len(tokens) <= 200:
            chunks.append(text)
        else:
            for i in range(0, len(tokens), 180):
                chunk = tokens[i:i + 200]

                chunks.append(
                    encoder.tokenizer.decode(chunk)
                )

        groups.append((start, len(chunks)))

    embeddings = encoder.encode(
        chunks,
        batch_size=32,
        show_progress_bar=True,
        normalize_embeddings=True
    )

    pooled = np.array([
        embeddings[start:end].mean(axis=0)
        for start, end in groups
    ])

    norms = np.linalg.norm(
        pooled, axis=1, keepdims=True
    )

    return pooled / np.maximum(norms, 1e-12)

# Generate semantic embeddings
print("\nEncoding training clauses...")
train_embeddings = encode_texts(X_train)

print("\nEncoding validation clauses...")
val_embeddings = encode_texts(X_val)

# Train classifier
print("\nTraining semantic classifier...")

classifier = LogisticRegression(
    max_iter=2000,
    class_weight="balanced",
    random_state=42
)

classifier.fit(train_embeddings, y_train)

# Evaluate semantic model
semantic_predictions = classifier.predict(
    val_embeddings
)

print("\nSEMANTIC MODEL - REAL VALIDATION RESULTS")

print(classification_report(
    y_val,
    semantic_predictions,
    labels=CATEGORIES,
    zero_division=0
))

# Load previous baseline
baseline = joblib.load(
    MODELS / "baseline_model.joblib"
)

baseline_predictions = baseline.predict(X_val)

# Compare the two models
print("\nMODEL COMPARISON")

for name, predictions in [
    ("TF-IDF Baseline", baseline_predictions),
    ("MiniLM Semantic", semantic_predictions)
]:
    accuracy = accuracy_score(y_val, predictions)

    macro_f1 = f1_score(
        y_val,
        predictions,
        labels=CATEGORIES,
        average="macro",
        zero_division=0
    )

    false_indemnification = sum(
        predictions == "indemnification"
    )

    print(f"\n{name}")
    print(f"Accuracy: {accuracy:.4f}")
    print(f"Macro F1: {macro_f1:.4f}")
    print(
        "False indemnification predictions:",
        false_indemnification
    )

# Evaluate synthetic indemnification separately
if X_syn:
    syn_embeddings = encode_texts(X_syn)

    print("\nSYNTHETIC INDEMNIFICATION RESULTS")

    print(classification_report(
        y_syn,
        classifier.predict(syn_embeddings),
        zero_division=0
    ))

# Save semantic classifier
joblib.dump(
    {
        "classifier": classifier,
        "encoder_name": MODEL_NAME,
        "chunk_size": 200,
        "chunk_stride": 180
    },
    MODELS / "semantic_model.joblib"
)

print("\nSemantic model saved successfully.")

# Example predictions
examples = [
    "Either party may bring this agreement to an end.",
    "The supplier shall hold the customer harmless.",
    "Neither party shall be responsible for damages.",
    "All invoices must be paid within thirty days."
]

embeddings = encode_texts(examples)
predictions = classifier.predict(embeddings)
probabilities = classifier.predict_proba(embeddings)

print("\nEXAMPLE PREDICTIONS")

for text, category, scores in zip(
    examples, predictions, probabilities
):
    print("\nClause:", text)
    print("Category:", category)
    print(f"Model score: {max(scores):.2%}")

print("\nSEMANTIC MODEL TRAINING COMPLETED!")