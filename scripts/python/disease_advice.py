
"""Rule-based disease and pest advice for maize, beans and potato. Not a trained model."""

from pathlib import Path

import pandas as pd


DATA = Path(__file__).resolve().parents[2] / "data"

RULES = pd.read_csv(DATA / "reference" / "crop_disease_risk.csv")

CROP = {
    "Maize": "maize",
    "Beans (mixed)": "beans",
    "Potato": "potato",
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
}  # MSV depends mainly on planting date, so it has no weather rule


def assess(county, crop, season, rain_mm, temp_c):
    """Return the diseases listed for this county and crop, with a concern level."""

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

        results.append({
            "disease": rule.disease_name,
            "level": "Higher concern" if raised else "Watch",
            "advice": rule.risk_notes,
        })

    return results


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
