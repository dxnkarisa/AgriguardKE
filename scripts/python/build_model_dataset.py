
"""Join cleaned yields with climate and soil. Rain is matched to the growing season."""

from pathlib import Path

import numpy as np
import pandas as pd


DATA = Path(__file__).resolve().parents[2] / "data"
PROC = DATA / "processed"

y = pd.read_csv(PROC / "yield_clean.csv")

climate = pd.read_csv(PROC / "county_climate_yearly.csv")

soil = pd.read_csv(DATA / "reference" / "county_soil_aez.csv")

y = y.rename(columns={
    "admin_1": "county",
    "product": "crop",
    "season_name": "season",
    "harvest_year": "year",
    "yield": "yield_t_ha",
})

# Short rains are planted in the year before harvest, so join on planting year
df = y.merge(
    climate.rename(columns={"year": "planting_year"}),
    on=["county", "planting_year"],
    how="left",
)

df["season_rain_mm"] = np.select(
    [
        df["season"] == "Long",
        df["season"] == "Short",
    ],
    [
        df["long_rain_mm"],
        df["short_rain_mm"],
    ],
    default=df["annual_rain_mm"],
)

soil_cols = [
    "county",
    "agro_ecological_zone",
    "dominant_fao_soil",
    "typical_ph",
]

df = df.merge(
    soil[soil_cols],
    on="county",
    how="left",
)

keep = [
    "county",
    "crop",
    "season",
    "year",
    "season_rain_mm",
    "mean_temp_c",
    *soil_cols[1:],
    "yield_t_ha",
]

missing = df[keep].isna().any(axis=1)

df.loc[~missing, keep].to_csv(
    PROC / "model_training_panel.csv",
    index=False,
)

print(
    f"rows: {(~missing).sum()}, "
    f"dropped for missing values: {missing.sum()}"
)
