
"""Disease and pest advice combining rules with an optional RCMRD-trained classifier."""

from pathlib import Path

import pandas as pd
import joblib
import sklearn


DATA = Path(__file__).resolve().parents[2] / "data"
MODEL_FILE = DATA.parent / "models" / "disease_risk_model.pkl"

RULES = pd.read_csv(DATA / "reference" / "crop_disease_risk.csv")

CROP = {
    "Maize": "maize",
    "Beans (mixed)": "beans",
    "Potato": "potato",
    "Sorghum": "sorghum",
    "Millet": "millet",
    "Mung bean": "mung bean",
    "Cowpea": "cowpea",
    "Sweet Potatoes": "sweet potatoes",
    "Cassava": "cassava",
    "Wheat": "wheat",
    "Rice": "rice",
    "Banana": "banana",
}

RAIN = {
    "Long": "long_rain_mm",
    "Short": "short_rain_mm",
    "Annual": "annual_rain_mm",
}

# Weather that raises concern. rain_ratio = expected rain / county average; temp in deg C.
TRIGGERS = {
    "MLN": lambda ratio, temp: ratio >= 1 and temp >= 18,  # warm and humid
    "GLS": lambda ratio, temp: ratio >= 1 and temp <= 22,  # cool and wet
    "FAW": lambda ratio, temp: ratio < 0.75,  # dry spell
    "LB": lambda ratio, temp: ratio >= 1 and temp <= 20,  # cool and wet
    "BW": lambda ratio, temp: ratio >= 1 and temp >= 18,  # warm, wet soil
    "ANT": lambda ratio, temp: ratio >= 1,  # wet
    "BR": lambda ratio, temp: ratio >= 1,  # humid
    "ALS": lambda ratio, temp: ratio >= 1,  # long leaf wetness
    "ANTH": lambda ratio, temp: ratio >= 1 and temp >= 20,
    "SFLY": lambda ratio, temp: ratio < 0.85,
    "DM": lambda ratio, temp: ratio >= 1 and temp <= 24,
    "PB": lambda ratio, temp: ratio >= 1 and temp >= 24,
    "APH": lambda ratio, temp: ratio < 0.85,
    "SWB": lambda ratio, temp: ratio < 0.9,
    "RUST": lambda ratio, temp: ratio >= 1 and temp <= 24,
    "BLAST": lambda ratio, temp: ratio >= 1 and temp <= 28,
    "SB": lambda ratio, temp: ratio >= 1 and temp >= 24,
    "SIG": lambda ratio, temp: ratio >= 1 and temp >= 20,
    "WEEVIL": lambda ratio, temp: ratio < 0.9,
    "CBSD": lambda ratio, temp: ratio >= 1 and temp >= 24,
    "CMD": lambda ratio, temp: ratio < 0.9,
}  # MSV depends mainly on planting date, so it has no weather rule


def predict_risk(crop, pest_name, rainfall_ratio, temp_c):
    """Predict Low, Medium, or High risk from RCMRD-trained observations."""
    if not MODEL_FILE.exists():
        return None

    try:
        bundle = joblib.load(MODEL_FILE)
        saved_version = bundle.get("sklearn_version")
        if saved_version and saved_version != sklearn.__version__:
            return None
    except (AttributeError, EOFError, ImportError, OSError, TypeError, ValueError):
        return None
    features = bundle["features"]
    cleaned = pd.read_csv(DATA / "processed" / "rcmrd_disease_risk_clean.csv",
                          usecols=["crop_name", "latitude", "longitude", "crop_age"])

    crop_key = str(CROP.get(crop, crop)).upper()
    crop_aliases = {
        "SWEET POTATO": ["SWEET POTATO", "SWEET POTATOES"],
        "POTATO": ["POTATO", "POTATOES"],
        "BEANS": ["BEANS", "BEANS (COMMON BEANS, FRENCH BEANS, PEAS)"],
        "MAIZE": ["MAIZE"],
    }
    aliases = crop_aliases.get(crop_key, [crop_key])
    crop_rows = cleaned[
        cleaned["crop_name"].astype("string").str.upper().isin(aliases)
    ]
    if crop_rows.empty:
        crop_rows = cleaned

    rainfall = "HIGH" if rainfall_ratio >= 1 else ("LOW" if rainfall_ratio < 0.75 else "MEDIUM")
    vegetation = "DRYING" if rainfall_ratio < 0.75 or temp_c > 30 else "GREEN"

    observation = {
        "category": "DISEASE",
        "crop_name": crop_key,
        "pest_name": str(pest_name).upper(),
        "crop_stage": "VEGETATIVE",
        "rainfall": rainfall,
        "vegetation": vegetation,
        "crop_age": crop_rows["crop_age"].median(),
        "latitude": crop_rows["latitude"].median(),
        "longitude": crop_rows["longitude"].median(),
    }
    row = pd.DataFrame([{column: observation[column] for column in features}])
    return str(bundle["model"].predict(row)[0]).title()


def assess(county, crop, season, rain_mm, temp_c):
    """Return the diseases listed for this county and crop, with a concern level."""
    return assess_details(county, crop, season, rain_mm, temp_c)["items"]


def assess_details(county, crop, season, rain_mm, temp_c):
    """Return disease items and a summary of the RCMRD model result."""

    climate = pd.read_csv(DATA / "processed" / "county_climate_yearly.csv")

    usual = climate.loc[
        climate["county"] == county,
        RAIN[season],
    ].mean()

    if pd.isna(usual) or usual <= 0:
        raise ValueError(f"No rainfall record for {county}")

    results = []

    for rule in RULES[RULES["crop"] == CROP.get(crop)].itertuples():
        listed = [
            c.strip()
            for c in rule.endemic_counties.split(",")
        ]

        if county not in listed and "All" not in listed:
            continue

        trigger = TRIGGERS.get(rule.disease_id)
        raised = (
            trigger is not None
            and trigger(rain_mm / usual, temp_c)
        )

        model_level = predict_risk(
            crop,
            rule.disease_name,
            rain_mm / usual,
            temp_c,
        )
        level = model_level if model_level is not None else (
            "High" if raised else "Low"
        )

        results.append({
            "disease": rule.disease_name,
            "level": level,
            "advice": rule.risk_notes,
        })

    counts = {
        level: sum(item["level"] == level for item in results)
        for level in ["Low", "Medium", "High"]
    }
    return {
        "items": results,
        "counts": counts,
        "model_used": MODEL_FILE.exists(),
    }


if __name__ == "__main__":
    for crop, county in [
        ("Maize", "Nakuru"),
        ("Beans (mixed)", "Kakamega"),
        ("Potato", "Nyandarua"),
    ]:
        print(f"\n{crop}, {county}, long rains, 700 mm, 18 C")

        for item in assess(county, crop, "Long", 700, 18):
            print(
                f"  {item['level']:<15} "
                f"{item['disease']}: {item['advice']}"
            )
