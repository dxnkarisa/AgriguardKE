"""Train a low/medium/high crop disease and pest risk classifier from RCMRD data."""

from pathlib import Path

import joblib
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from clean_disease import clean_disease_data


ROOT = Path(__file__).resolve().parents[2]
CLEANED = ROOT / "data" / "processed" / "rcmrd_disease_risk_clean.csv"
MODEL = ROOT / "models" / "disease_risk_model.pkl"

TARGET = "risk"
FEATURES = ["category", "crop_name", "pest_name", "crop_stage",
            "rainfall", "vegetation", "crop_age", "latitude", "longitude"]


def main():
    data = clean_disease_data()
    print(f"Clean observations: {len(data)}")
    print(data[TARGET].value_counts().to_string())

    train, test = train_test_split(
        data,
        test_size=0.2,
        random_state=42,
        stratify=data[TARGET],
    )

    categorical = [column for column in FEATURES if column not in {
        "crop_age", "latitude", "longitude",
    }]
    numeric = ["crop_age", "latitude", "longitude"]

    preprocessing = ColumnTransformer([
        ("categorical", Pipeline([
            ("impute", SimpleImputer(strategy="most_frequent")),
            ("encode", OneHotEncoder(handle_unknown="ignore")),
        ]), categorical),
        ("numeric", Pipeline([
            ("impute", SimpleImputer(strategy="median")),
        ]), numeric),
    ])

    model = Pipeline([
        ("preprocess", preprocessing),
        ("classifier", RandomForestClassifier(
            n_estimators=300,
            max_depth=20,
            min_samples_leaf=5,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )),
    ])
    model.fit(train[FEATURES], train[TARGET])

    predictions = model.predict(test[FEATURES])
    print("\nClassification report:")
    print(classification_report(test[TARGET], predictions, digits=3))
    print("Confusion matrix:")
    print(confusion_matrix(test[TARGET], predictions,
                           labels=["LOW", "MEDIUM", "HIGH"]))

    MODEL.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({
        "model": model,
        "features": FEATURES,
        "label_order": ["LOW", "MEDIUM", "HIGH"],
        "cleaned_data": str(CLEANED),
        "sklearn_version": sklearn.__version__,
    }, MODEL)
    print(f"Saved cleaned data to {CLEANED}")
    print(f"Saved model bundle to {MODEL}")


if __name__ == "__main__":
    main()
