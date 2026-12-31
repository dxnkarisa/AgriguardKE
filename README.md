# AgriGuardKE: Smart Kenyan Farm Advisory

A Flask web app that helps explore crop yield, seasonal rainfall and drought, and disease and pest risk across Kenya's counties. Built with scikit-learn as a student project.

> **Note:** AgriGuard-KE is a learning and research prototype. Its estimates are uncertain and should not replace advice from a county agricultural officer or KALRO.

## Features

| Feature | What it does | Method |
|---|---|---|
| Yield estimate | Yield in t/ha for 12 crops | Random Forest for maize, historical county average for the rest |
| Rainfall and drought | Long or short rains estimate, with a drought flag | Linear regression |
| Disease and pest risk | Concern level and notes across supported crops | Weather rules plus an optional RCMRD-trained classifier |
| Saved results | Keeps selected yield and disease-risk results private to the signed-in user | SQLite |

**Crops:** maize, beans, potato, sorghum, millet, green grams (mung bean), cowpea, sweet potatoes, cassava, wheat, rice and banana.

## Yield results

Test years are 2020 onwards. The baseline is the historical county average from the training years.

| Crop | Test rows | R² | RMSE (t/ha) | MAE (t/ha) | Baseline R² |
|---|---|---|---|---|---|
| **Maize (Random Forest)** | 441 | **0.531** | **0.642** | **0.497** | 0.406 |
| Beans | 355 | -0.774 | 0.542 | 0.465 | same |
| Potato | 29 | 0.578 | 2.371 | 1.826 | same |
| Millet | 31 | 0.532 | 0.282 | 0.234 | same |
| Rice | 14 | 0.438 | 1.001 | 0.840 | same |
| Sorghum | 43 | 0.371 | 0.428 | 0.331 | same |
| Wheat | 15 | 0.313 | 0.806 | 0.663 | same |
| Banana | 82 | 0.305 | 9.929 | 7.536 | same |
| Cassava | 36 | 0.292 | 5.532 | 4.226 | same |
| Sweet potatoes | 41 | 0.228 | 5.865 | 4.211 | same |
| Green grams | 31 | 0.226 | 0.323 | 0.258 | same |
| Cowpea | 39 | -0.933 | 0.493 | 0.398 | same |

**How to read this**

- Only maize uses a forecasting model. It beats the baseline but does not reach the project's R² target of 0.6.
- A negative R² means the estimate did worse than the average of the test values.
- The method for each crop was chosen after looking at test results, so the scores are likely optimistic.
- Several crops have few test rows, so their scores are unstable.

## How the yield model works

1. The **reference** is the average of the county's last 5 yield records for that crop and season.
2. For maize, a Random Forest predicts how far the yield will be from that reference, using crop and season indicators, the reference, rainfall difference from usual, season rainfall and mean temperature.
3. All other crops return the county's all-year average.
4. If a county has no record for a crop, the all-county crop average is used and the app says so.

The forest is trained on maize, beans and potato rows. Soil and agro-ecological zone are shown for context but are not model inputs.

## Project structure

```
AgriguardKE/
├── agriguardke_frontend/    Flask app (app.py, templates, static files)
├── scripts/python/          Data download, cleaning, training and experiments
├── data/
│   ├── raw/                 Source files and download caches
│   ├── processed/           Cleaned tables, train and test splits
│   └── reference/           County soil, disease and fertiliser tables
└── models/                  Saved models and result tables
```

| Script | Purpose |
|---|---|
| `fetch_climate.py` | Daily rain and temperature from Open-Meteo |
| `fetch_humidity_temp.py` | Monthly temperature and humidity from NASA POWER |
| `clean_yield.py` | Clean yield records and drop implausible values |
| `build_model_dataset.py` | Join yields with climate and soil |
| `split.py` | Split by year into train and test |
| `train_yield.py` | Train and score the yield model |
| `train_rainfall.py` | Train and score the rainfall model |
| `residual_yields.py` | Yield model class used by training and the app |
| `disease_advice.py` | Disease and pest rules |
| `experiment*.py`, `tune_yield.py` | Model comparisons, not needed to run the app |

## Getting started

You need Python 3 and `curl`.

```bash
git clone <your-repository-url>
cd AgriguardKE
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install flask pandas numpy scikit-learn joblib
```

### Build the data and models

Run from the project root, in this order:

```bash
python scripts/python/fetch_climate.py
python scripts/python/fetch_humidity_temp.py
python scripts/python/clean_yield.py
python scripts/python/build_model_dataset.py
python scripts/python/split.py
python scripts/python/train_yield.py
python scripts/python/train_rainfall.py
```

Retrain after changing `residual_yields.py`, and keep any copy in `agriguardke_frontend/` identical.

### Run the app

```bash
python agriguardke_frontend/app.py
```

Farmer accounts can be created from the home page. To provision an agricultural officer account privately, run this from the project root; Flask prompts for the password without echoing it:

```bash
flask --app agriguardke_frontend.app create-user officer1 --role agricultural_officer
```

Yield and disease-risk results are stored only after the signed-in user selects **Save to history**. The saved-results page is available from the dashboard. Rainfall estimates are not saved in this first increment. The SQLite database is created at `agriguardke_frontend/instance/agriguard.sqlite3`; set `AGRIGUARD_DATABASE` to use another path. User passwords are stored as password hashes, not plaintext.

| Route | Page |
|---|---|
| `/` | Home |
| `/login` | Sign in |
| `/register` | Create a farmer account |
| `/dashboard` | Dashboard |
| `/yield-prediction` | Yield estimate |
| `/rainfall-drought` | Rainfall and drought |
| `/disease-risk` | Disease and pest risk |
| `/prediction-history` | Saved yield and disease-risk results |

### Optional settings

| Variable | Use |
|---|---|
| `PORT` | Port to run on (default 5000) |
| `FLASK_SECRET_KEY` | Session secret (random if unset) |
| `AGRIGUARD_DATABASE` | Optional path for the SQLite database |
| `AGRIGUARD_ACCESS_USERNAME`, `AGRIGUARD_ACCESS_PASSWORD` | Optional extra HTTP Basic Auth layer for a demo tunnel |

## Data sources

- **Yields:** HarvestStat Africa
- **Daily climate:** Open-Meteo historical archive
- **Monthly temperature and humidity:** NASA POWER
- **County boundaries:** geoBoundaries
- **Soil, disease and fertiliser tables:** project reference files in `data/reference/`

Each source has its own terms of use.

## Limitations

- Fertiliser, seed variety, farm management and measured pest damage are not included.
- Climate values are taken at one point per county.
- The rainfall model is weak: in `train_rainfall.py`, test R² was 0.246 for long rains and 0.064 for short rains. The app also sets the temperature and humidity anomalies to zero, so its estimates can differ from those scored.
- A rainfall drought flag means rain below 75% of the county's usual amount. This threshold is a project assumption.
- Yield cleaning limits for each crop are project assumptions.

## Future work

- Collect fertiliser, seed variety and pest records by county and season.
- Use measured temperature and humidity in the app's rainfall estimate.
- Extend disease rules to more crops.

## Author

Katana Daniel Karisa