from pathlib import Path
import json
import time

import joblib
import pandas as pd
import matplotlib.pyplot as plt

from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    ConfusionMatrixDisplay,
    f1_score
)

# Project directories
ROOT = Path(__file__).resolve().parents[1]

DATA = ROOT / "data" / "processed"
MODELS = ROOT / "models"
DOCS = ROOT / "docs"
FIGURES = DOCS / "figures"

FIGURES.mkdir(parents=True, exist_ok=True)

REAL_CATEGORIES = [
    "termination",
    "liability",
    "other"
]

ALL_CATEGORIES = [
    "termination",
    "liability",
    "indemnification",
    "other"
]

print("=" * 60)
print("LEGALGUARD AI - FINAL MODEL EVALUATION")
print("=" * 60)

# Load selected production model
model_path = MODELS / "baseline_model.joblib"

model = joblib.load(model_path)

print("\nSelected model: TF-IDF + Logistic Regression")

# Load datasets
train = pd.read_csv(DATA / "train.csv")
val = pd.read_csv(DATA / "val.csv")
test = pd.read_csv(DATA / "test.csv")

synthetic = pd.read_csv(
    DATA / "synthetic_indemnification.csv"
)

splits = synthetic["split"].astype(str).str.lower()

synthetic_train = synthetic[splits == "train"]
synthetic_val = synthetic[
    splits.isin(["val", "validation"])
]
synthetic_test = synthetic[splits == "test"]


def prepare(df):
    texts = df["clause_text"].fillna("").astype(str)

    labels = (
        df["clause_type"]
        .astype(str)
        .str.strip()
        .str.lower()
    )

    return texts, labels


def normalized_texts(df):
    return {
        " ".join(text.lower().split())
        for text in df["clause_text"].fillna("").astype(str)
    }


# Verify test-set integrity
development_data = pd.concat(
    [train, val, synthetic_train, synthetic_val],
    ignore_index=True
)

evaluation_data = pd.concat(
    [test, synthetic_test],
    ignore_index=True
)

if normalized_texts(development_data) & normalized_texts(
    evaluation_data
):
    raise ValueError("Test data leakage detected!")

if set(development_data["contract_id"]) & set(
    evaluation_data["contract_id"]
):
    raise ValueError("Contract-level leakage detected!")

print("\nData leakage check: PASSED")

X_test, y_test = prepare(test)

print("Real test examples:", len(test))
print("Synthetic test examples:", len(synthetic_test))

# Measure inference performance
start = time.perf_counter()

predictions = model.predict(X_test)
probabilities = model.predict_proba(X_test)

elapsed = time.perf_counter() - start

confidence = probabilities.max(axis=1)

# Calculate evaluation metrics
accuracy = accuracy_score(y_test, predictions)

macro_f1 = f1_score(
    y_test,
    predictions,
    labels=REAL_CATEGORIES,
    average="macro",
    zero_division=0
)

weighted_f1 = f1_score(
    y_test,
    predictions,
    average="weighted",
    zero_division=0
)

print("\nFINAL REAL-WORLD TEST RESULTS")

print(classification_report(
    y_test,
    predictions,
    labels=ALL_CATEGORIES,
    zero_division=0
))

print(f"Accuracy: {accuracy:.2%}")
print(f"Real-category Macro F1: {macro_f1:.2%}")
print(f"Weighted F1: {weighted_f1:.2%}")

print(f"Total inference time: {elapsed:.4f} seconds")
print(
    f"Average inference time: "
    f"{elapsed / len(test) * 1000:.4f} ms"
)

# Majority-class baseline
majority_predictions = ["other"] * len(y_test)

majority_accuracy = accuracy_score(
    y_test,
    majority_predictions
)

majority_f1 = f1_score(
    y_test,
    majority_predictions,
    labels=REAL_CATEGORIES,
    average="macro",
    zero_division=0
)

print("\nMAJORITY-CLASS BASELINE")
print(f"Accuracy: {majority_accuracy:.2%}")
print(f"Macro F1: {majority_f1:.2%}")

# Save confusion matrix
matrix = confusion_matrix(
    y_test,
    predictions,
    labels=ALL_CATEGORIES
)

fig, ax = plt.subplots(figsize=(9, 7))

display = ConfusionMatrixDisplay(
    confusion_matrix=matrix,
    display_labels=ALL_CATEGORIES
)

display.plot(
    ax=ax,
    cmap="Blues",
    colorbar=False
)

ax.set_title("LegalGuard AI - Final Test Confusion Matrix")

plt.xticks(rotation=25)
plt.tight_layout()

plt.savefig(
    FIGURES / "final_confusion_matrix.png",
    dpi=300
)

plt.close(fig)

# Save detailed predictions
results = test.copy()

results["predicted_category"] = predictions
results["model_score"] = confidence
results["correct"] = y_test.to_numpy() == predictions

results.to_csv(
    DOCS / "final_test_predictions.csv",
    index=False
)

# Per-class evaluation
report = classification_report(
    y_test,
    predictions,
    labels=ALL_CATEGORIES,
    output_dict=True,
    zero_division=0
)

report_df = pd.DataFrame(report).transpose()

report_df.to_csv(
    DOCS / "final_classification_report.csv"
)

# Performance visualization
performance = report_df.loc[
    REAL_CATEGORIES,
    ["precision", "recall", "f1-score"]
]

ax = performance.plot(
    kind="bar",
    figsize=(10, 6)
)

ax.set_title("LegalGuard AI - Final Classification Performance")
ax.set_ylabel("Score")
ax.set_ylim(0, 1.1)

plt.xticks(rotation=0)
plt.tight_layout()

plt.savefig(
    FIGURES / "final_model_performance.png",
    dpi=300
)

plt.close()

# Synthetic indemnification evaluation
synthetic_results = {}

if not synthetic_test.empty:

    X_syn, y_syn = prepare(synthetic_test)

    syn_predictions = model.predict(X_syn)

    synthetic_results = {
        "examples": len(synthetic_test),
        "accuracy": accuracy_score(
            y_syn,
            syn_predictions
        )
    }

    print("\nSYNTHETIC INDEMNIFICATION TEST")

    print(classification_report(
        y_syn,
        syn_predictions,
        zero_division=0
    ))

# Model size
model_size = model_path.stat().st_size / (1024 * 1024)

# Save final metrics
metrics = {
    "selected_model": "TF-IDF + Logistic Regression",
    "real_test_examples": len(test),
    "accuracy": float(accuracy),
    "macro_f1_real_categories": float(macro_f1),
    "weighted_f1": float(weighted_f1),
    "majority_baseline_accuracy": float(majority_accuracy),
    "majority_baseline_macro_f1": float(majority_f1),
    "inference_time_seconds": elapsed,
    "model_size_mb": model_size,
    "false_indemnification_predictions": int(
        sum(predictions == "indemnification")
    ),
    "synthetic_indemnification": synthetic_results
}

with open(
    DOCS / "final_evaluation_results.json",
    "w",
    encoding="utf-8"
) as file:
    json.dump(metrics, file, indent=4)

print(f"\nModel size: {model_size:.2f} MB")

print("\nGENERATED FILES:")
print("docs/final_evaluation_results.json")
print("docs/final_test_predictions.csv")
print("docs/final_classification_report.csv")
print("docs/figures/final_confusion_matrix.png")
print("docs/figures/final_model_performance.png")

print("\nFINAL MODEL EVALUATION COMPLETED!")