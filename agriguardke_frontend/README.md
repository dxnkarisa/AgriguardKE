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

## Current advisory behaviour

- If `models/yield_model.pkl` is absent, the app displays an explicitly labelled placeholder. It does **not** fabricate a yield value.
- Once the model exists, the app calls `model.predict()` with the feature names and order above.
- Rainfall estimates use the trained rainfall model. Disease risk combines county/weather rules with an optional RCMRD-trained classifier.

## Notes

- County-derived features are read from `data/reference/county_soil_aez.csv`; users do not enter them.
- Yield and disease forms support the crops configured in `app.py`; rainfall supports Long and Short seasons.
- Public registration creates farmer accounts only. Agricultural officer accounts must be provisioned from the command line with `flask --app agriguardke_frontend.app create-user <username> --role agricultural_officer`; the command prompts for a password.
- Signed-in users can choose to save yield estimates and disease-risk results. The save action preserves the exact displayed result in a signed snapshot; the history page rebuilds the result view without re-running the model or showing the original form. Rainfall results are not saved in this increment.
- SQLite is created at `instance/agriguard.sqlite3` when first needed. Set `AGRIGUARD_DATABASE` to change the database path. The `users` table stores a role and password hash; the `predictions` table links each saved result to its owner.
- Role-specific permissions, farm profiles, officer dashboards and administration remain future work. Roles are recorded now, but both supported roles currently use the same advisory tools.
- Set a stable `FLASK_SECRET_KEY` before deployment so sessions remain valid across restarts. Do not run Flask's development server in production.
