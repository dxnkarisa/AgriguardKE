from pathlib import Path
import joblib
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
KEYS, T = ["county", "crop", "season"], "yield_t_ha"
train = pd.read_csv(PROC / "train.csv").sort_values("year")
test = pd.read_csv(PROC / "test.csv")

g = train.groupby(KEYS)
stats = pd.DataFrame({"ref": g[T].apply(lambda s: s.tail(5).mean()),
                      "all_years": g[T].mean(), "rain_norm": g["season_rain_mm"].mean()})
crop_mean = train.groupby("crop")[T].mean()
fit = train.join(stats["rain_norm"], on=KEYS)
fit["ref"] = g[T].transform(lambda s: s.shift().rolling(5, min_periods=1).mean())
test = test.join(stats, on=KEYS)
for f, col in [(fit, "ref"), (test, "ref"), (test, "all_years")]:
    f[col] = f[col].fillna(f["crop"].map(crop_mean))
for f in (fit, test):
    f["rain_diff"] = f["season_rain_mm"] - f["rain_norm"].fillna(f["season_rain_mm"])

def features(f):
    return pd.get_dummies(f[["crop", "season"]]).join(f[["ref", "rain_diff", "season_rain_mm", "mean_temp_c"]])

X = features(fit)
forest = RandomForestRegressor(n_estimators=300, min_samples_leaf=10, random_state=42, n_jobs=-1)
forest.fit(X, fit[T] - fit["ref"])
test["forest"] = test["ref"] + forest.predict(features(test).reindex(columns=X.columns, fill_value=0))

for crop, c in test.groupby("crop"):
    for m in ["all_years", "forest"]:
        print(f"{crop:15} {m:10} R2={r2_score(c[T], c[m]):.3f} "
              f"RMSE={mean_squared_error(c[T], c[m]) ** 0.5:.3f} MAE={mean_absolute_error(c[T], c[m]):.3f}")

(ROOT / "models").mkdir(exist_ok=True)
# Experimental output only: keep separate so it never overwrites the Flask model artifact.
joblib.dump({"forest": forest, "columns": list(X.columns), "stats": stats},
            ROOT / "models" / "experimental_yield_model.pkl")
print("Saved experimental bundle to models/experimental_yield_model.pkl")