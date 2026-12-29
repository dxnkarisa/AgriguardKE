from pathlib import Path
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_squared_error, r2_score

PROC = Path(__file__).resolve().parents[2] / "data" / "processed"
KEYS, T = ["county", "crop", "season"], "yield_t_ha"
d = pd.read_csv(PROC / "train.csv").sort_values("year")
fit, val = d[d.year < 2017].copy(), d[d.year >= 2017].copy()

# Reference yield: mean of the previous 5 records, never the current one
fit["ref"] = fit.groupby(KEYS)[T].transform(lambda s: s.shift().rolling(5, min_periods=1).mean())
val = val.join(fit.groupby(KEYS)[T].apply(lambda s: s.tail(5).mean()).rename("ref"), on=KEYS)
val = val.join(fit.groupby(KEYS)[T].mean().rename("all_years"), on=KEYS)
rain = fit.groupby(KEYS)["season_rain_mm"].mean().rename("rain_norm")
fit, val = fit.join(rain, on=KEYS), val.join(rain, on=KEYS)

crop_mean = fit.groupby("crop")[T].mean()
for frame, col in [(fit, "ref"), (val, "ref"), (val, "all_years")]:
    frame[col] = frame[col].fillna(frame["crop"].map(crop_mean))
for frame in (fit, val):
    frame["rain_diff"] = frame["season_rain_mm"] - frame["rain_norm"].fillna(frame["season_rain_mm"])

def features(f):
    return pd.get_dummies(f[["crop", "season"]]).join(f[["ref", "rain_diff", "season_rain_mm", "mean_temp_c"]])

X = features(fit)
forest = RandomForestRegressor(n_estimators=300, min_samples_leaf=10, random_state=42, n_jobs=-1)
forest.fit(X, fit[T] - fit["ref"])
val["forest"] = val["ref"] + forest.predict(features(val).reindex(columns=X.columns, fill_value=0))

for crop, g in val.groupby("crop"):
    for m in ["all_years", "ref", "forest"]:
        print(f"{crop:15} {m:10} R2={r2_score(g[T], g[m]):.3f} RMSE={mean_squared_error(g[T], g[m]) ** 0.5:.3f}")