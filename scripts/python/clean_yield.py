
"""Clean the HarvestStat Kenya yields for the 12 supported crops. Raw data is never edited."""

from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"

# Upper limits in t/ha, project assumptions
MAX_YIELD = {
    "Maize": 6,
    "Beans (mixed)": 3,
    "Potato": 40,
    "Sorghum": 5,
    "Millet": 4,
    "Mung bean": 3,
    "Cowpea": 3,
    "Sweet Potatoes": 40,
    "Cassava": 50,
    "Wheat": 8,
    "Rice": 10,
    "Banana": 60,
}

CROPS = list(MAX_YIELD)
FIRST_YEAR = 1991  # climate data starts here

KEEP = [
    "admin_1",
    "product",
    "season_name",
    "harvest_year",
    "planting_year",
    "area",
    "production",
    "yield",
    "qc_flag",
]

log, rejected = [], []


def step(df, mask, reason):
    """Keep rows where mask is True; record the rest."""

    if reason != "other crops":
        rejected.append(df[~mask].assign(reason=reason))

    log.append({
        "step": reason,
        "removed": int((~mask).sum()),
        "remaining": int(mask.sum()),
    })

    return df[mask]


df = pd.read_csv(ROOT / "data" / "raw" / "harveststat_kenya.csv")[KEEP]

log.append({
    "step": "raw rows",
    "removed": 0,
    "remaining": len(df),
})

df = step(df, df["product"].isin(CROPS), "other crops")
df = step(df, df["harvest_year"] >= FIRST_YEAR, "before 1991")
df = step(df, df["qc_flag"] != 1, "qc_flag 1")

df = df.assign(**{
    "yield": df["yield"].fillna(
        df["production"] / df["area"].where(df["area"] > 0)
    )
})

df = step(df, df["yield"].notna(), "no yield")
df = step(df, df["yield"] > 0, "zero or negative yield")
df = step(
    df,
    df["yield"] <= df["product"].map(MAX_YIELD),
    "implausibly high yield",
)

keys = ["admin_1", "product", "harvest_year"]

seasonal = df["season_name"] != "Annual"

has_seasonal = seasonal.groupby(
    [df[k] for k in keys]
).transform("any")

df = step(
    df,
    seasonal | ~has_seasonal,
    "Annual row overlapping seasonal rows",
)

df = step(
    df,
    ~df.duplicated(keys + ["season_name"]),
    "duplicate",
)

PROC.mkdir(parents=True, exist_ok=True)

df.to_csv(PROC / "yield_clean.csv", index=False)
pd.concat(rejected).to_csv(PROC / "yield_rejected.csv", index=False)
pd.DataFrame(log).to_csv(PROC / "cleaning_log.csv", index=False)

print(pd.DataFrame(log).to_string(index=False))
print(df.groupby("product").size())
