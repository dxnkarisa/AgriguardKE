# AgriGuard-KE frontend starter

Flask + Jinja + Bootstrap + JavaScript interface for the AgriGuard-KE advisory platform.

## Expected project layout

Place this folder's `app.py`, `templates/`, `static/`, `requirements.txt` and `README.md` in the project root (or adapt `ROOT` if keeping a separate web folder). The app expects these existing project assets:

```text
data/reference/county_soil_aez.csv
models/yield_model.pkl
```

The county reference CSV must contain these exact columns:

```text
county,agro_ecological_zone,dominant_fao_soil,typical_ph
```

The prediction DataFrame is built in the exact feature order used by `train_yield.py`:

```python
TEXT_FEATURES = [
    "county", "crop", "season", "agro_ecological_zone", "dominant_fao_soil"
]
NUMERIC_FEATURES = ["season_rain_mm", "mean_temp_c", "typical_ph"]
```

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000`.

## Current model behaviour

- If `models/yield_model.pkl` is absent, the app displays an explicitly labelled placeholder. It does **not** fabricate a yield value.
- Once the model exists, the app calls `model.predict()` with the feature names and order above.
- Rainfall/drought and disease-risk pages are reserved placeholders until their models and inference inputs are ready.

## Notes

- County-derived features are read from `data/reference/county_soil_aez.csv`; users do not enter them.
- The form currently supports Maize, Beans (mixed), Potato and Long, Short, Annual seasons as requested.
- Authentication, user roles, farm profiles, SQLite history, officer views and administration are not implemented in this first frontend increment. They remain in the wider SRS scope and can be added in subsequent increments.
- Replace the development `secret_key` before deployment. Do not run Flask's development server in production.
