from pathlib import Path

import joblib
import pandas as pd
from flask import Flask, flash, redirect, render_template, request, url_for

ROOT = Path(__file__).resolve().parent
REFERENCE_FILE = ROOT / "data" / "reference" / "county_soil_aez.csv"
MODEL_FILE = ROOT / "models" / "yield_model.pkl"

# These names and their order must remain aligned with train_yield.py.
TEXT_FEATURES = ["county", "crop", "season", "agro_ecological_zone", "dominant_fao_soil"]
NUMERIC_FEATURES = ["season_rain_mm", "mean_temp_c", "typical_ph"]
MODEL_FEATURES = TEXT_FEATURES + NUMERIC_FEATURES

app = Flask(__name__)
app.secret_key = "replace-this-with-a-secure-secret-before-deployment"


def load_county_reference():
    """Load county-to-soil/AEZ lookups without inventing fallback values."""
    if not REFERENCE_FILE.exists():
        raise FileNotFoundError(f"County reference file not found: {REFERENCE_FILE}")

    reference = pd.read_csv(REFERENCE_FILE)
    required = {"county", "agro_ecological_zone", "dominant_fao_soil", "typical_ph"}
    missing = required.difference(reference.columns)
    if missing:
        raise ValueError("county_soil_aez.csv is missing required columns: " + ", ".join(sorted(missing)))

    reference["county"] = reference["county"].astype(str).str.strip()
    return reference.drop_duplicates(subset=["county"]).sort_values("county")


def get_yield_model():
    if not MODEL_FILE.exists():
        return None
    return joblib.load(MODEL_FILE)


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/dashboard")
def dashboard():
    model_ready = MODEL_FILE.exists()
    return render_template("dashboard.html", model_ready=model_ready)


@app.route("/yield-prediction", methods=["GET", "POST"])
def yield_prediction():
    try:
        counties = load_county_reference()["county"].tolist()
    except (FileNotFoundError, ValueError, pd.errors.ParserError) as exc:
        counties = []
        flash(f"County reference data could not be loaded: {exc}", "danger")

    result = None
    submitted = None
    if request.method == "POST":
        submitted = {
            "county": request.form.get("county", "").strip(),
            "crop": request.form.get("crop", "").strip(),
            "season": request.form.get("season", "").strip(),
            "season_rain_mm": request.form.get("season_rain_mm", "").strip(),
            "mean_temp_c": request.form.get("mean_temp_c", "").strip(),
        }
        errors = []
        if submitted["county"] not in counties:
            errors.append("Select a county available in the county reference dataset.")
        if submitted["crop"] not in ["Maize", "Beans (mixed)", "Potato"]:
            errors.append("Select a supported crop.")
        if submitted["season"] not in ["Long", "Short", "Annual"]:
            errors.append("Select a valid season.")

        numeric_values = {}
        for field, label, minimum, maximum in [
            ("season_rain_mm", "Expected season rainfall", 0, 5000),
            ("mean_temp_c", "Mean temperature", -5, 55),
        ]:
            try:
                value = float(submitted[field])
                if not minimum <= value <= maximum:
                    raise ValueError
                numeric_values[field] = value
            except (TypeError, ValueError):
                errors.append(f"{label} must be a number between {minimum} and {maximum}.")

        if errors:
            for error in errors:
                flash(error, "danger")
        else:
            county_row = load_county_reference().loc[lambda df: df["county"] == submitted["county"]].iloc[0]
            try:
                typical_ph = float(county_row["typical_ph"])
                if pd.isna(typical_ph):
                    raise ValueError
            except (TypeError, ValueError):
                flash("The selected county has no valid typical_ph value in the reference dataset.", "danger")
                return render_template("yield_prediction.html", counties=counties, result=None, submitted=submitted)

            model_input = pd.DataFrame([{
                "county": submitted["county"],
                "crop": submitted["crop"],
                "season": submitted["season"],
                "agro_ecological_zone": str(county_row["agro_ecological_zone"]),
                "dominant_fao_soil": str(county_row["dominant_fao_soil"]),
                "season_rain_mm": numeric_values["season_rain_mm"],
                "mean_temp_c": numeric_values["mean_temp_c"],
                "typical_ph": typical_ph,
            }], columns=MODEL_FEATURES)

            model = get_yield_model()
            if model is None:
                result = {
                    "status": "placeholder",
                    "message": "Yield model not trained yet. This is a placeholder state, not a prediction.",
                    "yield_t_ha": None,
                    "agro_ecological_zone": county_row["agro_ecological_zone"],
                    "dominant_fao_soil": county_row["dominant_fao_soil"],
                    "typical_ph": typical_ph,
                }
            else:
                prediction = float(model.predict(model_input)[0])
                result = {
                    "status": "model",
                    "yield_t_ha": round(prediction, 2),
                    "agro_ecological_zone": county_row["agro_ecological_zone"],
                    "dominant_fao_soil": county_row["dominant_fao_soil"],
                    "typical_ph": typical_ph,
                }

    return render_template("yield_prediction.html", counties=counties, result=result, submitted=submitted)


@app.route("/rainfall-drought")
def rainfall_drought():
    return render_template("module_placeholder.html", page_title="Rainfall & drought outlook", module_name="Rainfall and drought", description="Seasonal rainfall outlook and drought-risk classification will appear here when the rainfall model is trained and integrated.")


@app.route("/disease-risk")
def disease_risk():
    return render_template("module_placeholder.html", page_title="Crop disease risk", module_name="Disease risk", description="Crop disease-risk level, probability and county/crop disease context will appear here when the classifier is trained and integrated.")


if __name__ == "__main__":
    app.run(debug=True)
