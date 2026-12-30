"""Clean RCMRD surveillance observations for disease-risk model training."""

from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
RCMRD = ROOT / "data" / "raw" / "rcmrd"
OUTPUT = ROOT / "data" / "processed" / "rcmrd_disease_risk_clean.csv"

KEEP_COLUMNS = [
    "category",
    "crop_name",
    "pest_name",
    "crop_stage",
    "rainfall",
    "vegetation",
    "crop_age",
    "latitude",
    "longitude",
]
TARGET = "risk"


def clean_disease_data():
    frames = []
    for path in RCMRD.glob("*.csv"):
        if path.name == "catalogue.csv":
            continue

        frame = pd.read_csv(path)
        if "infestatio" not in frame.columns:
            continue

        frame = frame.rename(columns={"infestatio": TARGET})
        frame[TARGET] = frame[TARGET].astype("string").str.strip().str.upper()
        frame = frame.loc[frame[TARGET].isin(["LOW", "MEDIUM", "HIGH"])].copy()

        for column in KEEP_COLUMNS:
            if column not in frame.columns:
                frame[column] = pd.NA

        frames.append(frame[KEEP_COLUMNS + [TARGET]])

    if not frames:
        raise ValueError("No RCMRD observations contain a LOW/MEDIUM/HIGH risk label")

    cleaned = pd.concat(frames, ignore_index=True)
    for column in ["category", "crop_name", "pest_name", "crop_stage",
                   "rainfall", "vegetation"]:
        cleaned[column] = (
            cleaned[column].astype("string").str.strip().str.upper().fillna("UNKNOWN")
        )

    cleaned["crop_age"] = pd.to_numeric(cleaned["crop_age"], errors="coerce")
    cleaned["latitude"] = pd.to_numeric(cleaned["latitude"], errors="coerce")
    cleaned["longitude"] = pd.to_numeric(cleaned["longitude"], errors="coerce")

    cleaned = cleaned.dropna(subset=["crop_name", "latitude", "longitude"])
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    cleaned.to_csv(OUTPUT, index=False)
    return cleaned


if __name__ == "__main__":
    cleaned = clean_disease_data()
    print(f"saved {len(cleaned)} cleaned observations to {OUTPUT}")
