
"""Self-contained residual-forest yield pipeline used by training and Flask."""

from __future__ import annotations

import numpy as np
import pandas as pd

from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.ensemble import RandomForestRegressor
from sklearn.utils.validation import check_is_fitted


KEYS = ["county", "crop", "season"]

FOREST_CROP = "Maize"  # every other crop gets the county average

FOREST_TRAINING_CROPS = ["Maize", "Beans (mixed)", "Potato"]

REQUIRED_PREDICT_COLUMNS = [
    "county",
    "crop",
    "season",
    "season_rain_mm",
    "mean_temp_c",
]


def _features(frame: pd.DataFrame) -> pd.DataFrame:
    return pd.get_dummies(frame[["crop", "season"]]).join(
        frame[["ref", "rain_diff", "season_rain_mm", "mean_temp_c"]]
    )


class ResidualYieldPipeline(BaseEstimator, RegressorMixin):
    """Predict maize as a trailing-5-yield reference plus a Random Forest residual.

    All other crops return the county's all-year average.

    ``fit`` expects ``year`` in ``X`` to build leakage-free trailing references.
    ``predict`` needs only the columns supplied by the web form (plus optional
    county context columns, which are ignored safely).
    """

    def __init__(
        self,
        n_estimators=300,
        min_samples_leaf=10,
        random_state=42,
        n_jobs=-1,
    ):
        self.n_estimators = n_estimators
        self.min_samples_leaf = min_samples_leaf
        self.random_state = random_state
        self.n_jobs = n_jobs

    def fit(self, X: pd.DataFrame, y) -> "ResidualYieldPipeline":
        if "year" not in X.columns:
            raise ValueError(
                "X must include 'year' during fit to compute trailing yield means"
            )

        frame = X.copy()
        frame["_target"] = np.asarray(y, dtype=float)
        frame = frame.sort_values("year")

        grouped = frame.groupby(KEYS, sort=True)

        stats = pd.DataFrame({
            "ref": grouped["_target"].apply(lambda s: s.tail(5).mean()),
            "rain_norm": grouped["season_rain_mm"].mean(),
            "average": grouped["_target"].mean(),
        })

        self.stats_ = stats
        self.crop_mean_ = frame.groupby("crop")["_target"].mean()
        self.global_mean_ = float(frame["_target"].mean())

        frame = frame.join(stats["rain_norm"], on=KEYS)

        frame["ref"] = frame.groupby(KEYS, sort=True)["_target"].transform(
            lambda s: s.shift().rolling(5, min_periods=1).mean()
        )

        frame["ref"] = (
            frame["ref"]
            .fillna(frame["crop"].map(self.crop_mean_))
            .fillna(self.global_mean_)
        )

        frame["rain_diff"] = (
            frame["season_rain_mm"]
            - frame["rain_norm"].fillna(frame["season_rain_mm"])
        )

        frame = frame[frame["crop"].isin(FOREST_TRAINING_CROPS)]

        design = _features(frame)
        self.columns_ = list(design.columns)

        self.forest_ = RandomForestRegressor(
            n_estimators=self.n_estimators,
            min_samples_leaf=self.min_samples_leaf,
            random_state=self.random_state,
            n_jobs=self.n_jobs,
        )

        self.forest_.fit(design, frame["_target"] - frame["ref"])

        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        check_is_fitted(self, ["forest_", "stats_", "columns_"])

        missing = [
            col for col in REQUIRED_PREDICT_COLUMNS
            if col not in X.columns
        ]

        if missing:
            raise ValueError(
                "Missing required prediction columns: " + ", ".join(missing)
            )

        frame = X.reset_index(drop=True).join(self.stats_, on=KEYS).copy()

        fallback = (
            frame["crop"]
            .map(self.crop_mean_)
            .fillna(self.global_mean_)
        )

        frame["ref"] = frame["ref"].fillna(fallback)

        frame["rain_diff"] = (
            frame["season_rain_mm"]
            - frame["rain_norm"].fillna(frame["season_rain_mm"])
        )

        design = _features(frame).reindex(
            columns=self.columns_,
            fill_value=0,
        )

        forest = (
            frame["ref"].to_numpy()
            + self.forest_.predict(design)
        )

        average = frame["average"].fillna(fallback).to_numpy()

        return np.where(
            frame["crop"] == FOREST_CROP,
            forest,
            average,
        )
