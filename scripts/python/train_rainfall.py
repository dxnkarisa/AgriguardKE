"""Forecast seasonal rain: past rain plus temperature and humidity."""
from pathlib import Path

import joblib
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL = ["last_year", "mean_5y", "long_run_mean"]
FEATURES = ORIGINAL + ["temp_anomaly", "humidity_anomaly"]
DROUGHT = 0.75  # below 75% of the county's usual rain (project assumption)

PROC = ROOT / "data" / "processed"
climate = pd.read_csv(PROC / "county_climate_yearly.csv")
monthly = pd.read_csv(PROC / "county_temp_humidity_monthly.csv")


def before_season(season):
    """Average temperature and humidity in the months just before the rains."""
    m = monthly.copy()
    if season == "Long":   # December to February, counted in the year the rains fall
        m = m[m["month"].isin([12, 1, 2])]
        m["year"] += (m["month"] == 12).astype(int)
    else:                  # July to September
        m = m[m["month"].isin([7, 8, 9])]
    g = m.groupby(["county", "year"])
    full = g.size() == 3
    return g[["temp_c", "humidity"]].mean()[full].reset_index()


frames = []
for season, column in [("Long", "long_rain_mm"), ("Short", "short_rain_mm")]:
    d = climate[["county", "year", column]].rename(columns={column: "rain"})
    d = d.merge(before_season(season), on=["county", "year"], how="left")
    d = d.sort_values(["county", "year"]).assign(season=season)
    g = d.groupby("county")
    # shift(1) means only earlier years are used
    d["last_year"] = g["rain"].shift(1)
    d["mean_5y"] = g["rain"].transform(lambda s: s.shift(1).rolling(5).mean())
    d["long_run_mean"] = g["rain"].transform(lambda s: s.shift(1).expanding().mean())
    for name, source in [("temp_anomaly", "temp_c"), ("humidity_anomaly", "humidity")]:
        d[name] = d[source] - g[source].transform(lambda s: s.shift(1).expanding().mean())
    frames.append(d.dropna())
data = pd.concat(frames)

years = sorted(data["year"].unique())
cut = years[int(len(years) * 0.8)]
results, models = [], {}
for season, d in data.groupby("season"):
    periods = [("validation", d[d["year"] < cut - 6], d[(d["year"] >= cut - 6) & (d["year"] < cut)]),
               ("test", d[d["year"] < cut], d[d["year"] >= cut])]
    for period, train, check in periods:
        dry = check["rain"] < DROUGHT * check["long_run_mean"]
        predictions = {"county average": check["long_run_mean"]}
        for name, columns in [("original", ORIGINAL), ("with new inputs", FEATURES)]:
            model = LinearRegression().fit(train[columns], train["rain"])
            predictions[name] = model.predict(check[columns])
            if period == "test" and name == "with new inputs":
                models[season] = model
        for name, pred in predictions.items():
            flagged = pred < DROUGHT * check["long_run_mean"]
            results.append({"season": season, "period": period, "method": name,
                            "R2": r2_score(check["rain"], pred),
                            "RMSE": mean_squared_error(check["rain"], pred) ** 0.5,
                            "MAE": mean_absolute_error(check["rain"], pred),
                            "dry": int(dry.sum()), "caught": int((dry & flagged).sum()),
                            "false_alarms": int((~dry & flagged).sum())})

results = pd.DataFrame(results).round(3)
print(f"test years from {cut}")
print(results.to_string(index=False))

# Refit deployment models on all engineered observations after held-out evaluation.
models = {
    season: LinearRegression().fit(season_data[FEATURES], season_data["rain"])
    for season, season_data in data.groupby("season")
}

(ROOT / "models").mkdir(exist_ok=True)
results.to_csv(ROOT / "models" / "rainfall_results.csv", index=False)
joblib.dump({"models": models, "features": FEATURES, "drought_ratio": DROUGHT},
            ROOT / "models" / "rainfall_model.pkl")