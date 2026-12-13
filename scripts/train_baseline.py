from pathlib import Path

import pandas as pd
import joblib

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.metrics import classification_report


# Project directories
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
MODELS = ROOT / "models"

MODELS.mkdir(exist_ok=True)

print("=" * 50)
print("LEGALGUARD AI - NLP MODEL TRAINING")
print("=" * 50)


# Load datasets
train = pd.read_csv(DATA / "train.csv")
val = pd.read_csv(DATA / "val.csv")

synthetic = pd.read_csv(
    DATA / "synthetic_indemnification.csv"
)

# Keep synthetic training and validation data separate
splits = synthetic["split"].astype(str).str.lower()

synthetic_train = synthetic[splits == "train"]
synthetic_val = synthetic[
    splits.isin(["val", "validation"])
]

train = pd.concat(
    [train, synthetic_train],
    ignore_index=True
)

# Prepare text and labels
def prepare(df):
    text = df["clause_text"].fillna("").astype(str)
    labels = (
        df["clause_type"]
        .astype(str)
        .str.strip()
        .str.lower()
    )
    return text, labels


X_train, y_train = prepare(train)
X_val, y_val = prepare(val)

# Check for exact text leakage
train_texts = set(
    " ".join(t.lower().split()) for t in X_train
)

val_texts = set(
    " ".join(t.lower().split()) for t in X_val
)

if train_texts & val_texts:
    raise ValueError("Data leakage detected!")

print("\nTraining examples:", len(train))
print("Real validation examples:", len(val))

print("\nTraining category distribution:")
print(y_train.value_counts())


# Create the NLP classification pipeline
model = Pipeline([
    (
        "tfidf",
        TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=20000,
            sublinear_tf=True
        )
    ),
    (
        "classifier",
        LogisticRegression(
            max_iter=2000,
            class_weight="balanced",
            random_state=42
        )
    )
])


# Train the model
print("\nTraining NLP model...")

model.fit(X_train, y_train)

print("Training completed!")


# Evaluate on real validation data
predictions = model.predict(X_val)

print("\nREAL DATA VALIDATION RESULTS")

print(
    classification_report(
        y_val,
        predictions,
        labels=[
            "termination",
            "liability",
            "other"
        ],
        zero_division=0
    )
)


# Evaluate synthetic indemnification separately
if not synthetic_val.empty:
    X_syn, y_syn = prepare(synthetic_val)
    syn_predictions = model.predict(X_syn)

    print("\nSYNTHETIC INDEMNIFICATION RESULTS")
    print(
        classification_report(
            y_syn,
            syn_predictions,
            labels=["indemnification"],
            zero_division=0
        )
    )


# Save candidate model
model_path = MODELS / "baseline_model.joblib"

joblib.dump(model, model_path)

print("\nModel saved to:", model_path)


# Demonstrate predictions
examples = [
    "Either party may terminate this agreement.",
    "The supplier shall indemnify the customer.",
    "Neither party shall be liable for indirect damages.",
    "Payment shall be made within thirty days."
]

print("\nEXAMPLE PREDICTIONS")

for text in examples:
    prediction = model.predict([text])[0]
    confidence = model.predict_proba([text]).max()

    print("\nClause:", text)
    print("Category:", prediction)
    print(f"Model confidence: {confidence:.2%}")

print("\nTraining pipeline completed.")