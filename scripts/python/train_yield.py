"""Train the Random Forest yield model and compare it with a county-average baseline."""
from pathlib import Path

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
TEXT = ["county", "crop", "season", "agro_ecological_zone", "dominant_fao_soil"]
NUMBERS = ["season_rain_mm", "mean_temp_c", "typical_ph"]
TARGET = "yield_t_ha"

train, test = pd.read_csv(PROC / "train.csv"), pd.read_csv(PROC / "test.csv")

model = Pipeline([
    ("prepare", ColumnTransformer(
        [("text", OneHotEncoder(handle_unknown="ignore"), TEXT)], remainder="passthrough")),
    ("forest", RandomForestRegressor(n_estimators=300, min_samples_leaf=3,
                                     random_state=42, n_jobs=-1)),
])
model.fit(train[TEXT + NUMBERS], train[TARGET])
test = test.assign(model=model.predict(test[TEXT + NUMBERS]))

# Baseline: the average of past yields for the same county, crop and season
keys = ["county", "crop", "season"]
past = train.groupby(keys)[TARGET].mean().rename("baseline").reset_index()
test = test.merge(past, on=keys, how="left")
test["baseline"] = test["baseline"].fillna(test["crop"].map(train.groupby("crop")[TARGET].mean()))

results = []
for crop, group in [("All crops", test), *test.groupby("crop")]:
    for name in ["model", "baseline"]:
        actual, predicted = group[TARGET], group[name]
        results.append({"crop": crop, "method": name, "rows": len(group),
                        "R2": r2_score(actual, predicted),
                        "RMSE": mean_squared_error(actual, predicted) ** 0.5,
                        "MAE": mean_absolute_error(actual, predicted)})
results = pd.DataFrame(results).round(3)
print(results.to_string(index=False))

(ROOT / "models").mkdir(exist_ok=True)
results.to_csv(ROOT / "models" / "yield_results.csv", index=False)
joblib.dump(model, ROOT / "models" / "yield_model.pkl")