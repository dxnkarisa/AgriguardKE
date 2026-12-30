
"""Train the chosen residual-forest yield pipeline and save models/yield_model.pkl."""

from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd

from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)


ROOT = Path(__file__).resolve().parents[2]

FRONTEND_DIR = ROOT / "agriguardke_frontend"

if str(FRONTEND_DIR) not in sys.path:
    sys.path.insert(0, str(FRONTEND_DIR))


from residual_yields import ResidualYieldPipeline  # noqa: E402


PROC = ROOT / "data" / "processed"

TEXT = [
    "county",
    "crop",
    "season",
    "agro_ecological_zone",
    "dominant_fao_soil",
]

NUMBERS = [
    "season_rain_mm",
    "mean_temp_c",
    "typical_ph",
]

FORM_FEATURES = TEXT + NUMBERS

TARGET = "yield_t_ha"

KEYS = ["county", "crop", "season"]


train = pd.read_csv(PROC / "train.csv")
test = pd.read_csv(PROC / "test.csv")


model = ResidualYieldPipeline(
    n_estimators=300,
    min_samples_leaf=10,
    random_state=42,
    n_jobs=-1,
)

model.fit(
    train[FORM_FEATURES + ["year"]],
    train[TARGET],
)


# Predict using only the exact feature set supplied by app.py.
test["model"] = model.predict(test[FORM_FEATURES])


# Baseline: mean historical yield for the same county, crop, and season.
past = (
    train.groupby(KEYS)[TARGET]
    .mean()
    .rename("baseline")
    .reset_index()
)

test = test.merge(
    past,
    on=KEYS,
    how="left",
)

test["baseline"] = test["baseline"].fillna(
    test["crop"].map(train.groupby("crop")[TARGET].mean())
)


results = []

for crop, group in [("All crops", test), *test.groupby("crop")]:
    for name in ["model", "baseline"]:
        actual = group[TARGET]
        predicted = group[name]

        results.append({
            "crop": crop,
            "method": name,
            "rows": len(group),
            "R2": r2_score(actual, predicted),
            "RMSE": mean_squared_error(actual, predicted) ** 0.5,
            "MAE": mean_absolute_error(actual, predicted),
        })


results = pd.DataFrame(results).round(3)

print(results.to_string(index=False))


(ROOT / "models").mkdir(exist_ok=True)

results.to_csv(
    ROOT / "models" / "yield_results.csv",
    index=False,
)

model_path = ROOT / "models" / "yield_model.pkl"

joblib.dump(model, model_path)


# Confirm the saved artifact reloads and predicts identically from the form inputs alone.
reloaded = joblib.load(model_path)

assert np.allclose(
    reloaded.predict(test[FORM_FEATURES]),
    test["model"].to_numpy(),
)

print(
    f"Saved and reloaded {type(reloaded).__name__} at {model_path}"
)
