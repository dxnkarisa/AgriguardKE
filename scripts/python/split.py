
"""Split the model panel by year: the newest years (about 20% of rows) are the test set."""

from pathlib import Path

import pandas as pd


PROC = Path(__file__).resolve().parents[2] / "data" / "processed"

df = pd.read_csv(PROC / "model_training_panel.csv")

# Cut year comes from the original three crops, so adding crops does not move the test period
core = df[df["crop"].isin(["Maize", "Beans (mixed)", "Potato"])]

share = (
    core["year"]
    .value_counts()
    .sort_index()
    .cumsum() / len(core)
)

cut = share[share >= 0.8].index[0]

train = df[df["year"] < cut]
test = df[df["year"] >= cut]

train.to_csv(PROC / "train.csv", index=False)
test.to_csv(PROC / "test.csv", index=False)

print(
    f"test starts {cut}: train {len(train)}, "
    f"test {len(test)} ({len(test) / len(df):.0%})"
)
