
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
from datetime import datetime, timezone

from pathlib import Path

import click
import joblib
import pandas as pd

from flask import (
    Flask,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from itsdangerous import BadSignature, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash


FRONTEND_DIR = Path(__file__).resolve().parent

if str(FRONTEND_DIR) not in sys.path:
    sys.path.insert(0, str(FRONTEND_DIR))


PYTHON_SCRIPTS_DIR = FRONTEND_DIR.parent / "scripts" / "python"

if str(PYTHON_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(PYTHON_SCRIPTS_DIR))


from disease_advice import assess_details as assess_disease_risk  # noqa: E402
from residual_yields import ResidualYieldPipeline  # noqa: E402,F401


ROOT = FRONTEND_DIR.parent

REFERENCE_FILE = ROOT / "data" / "reference" / "county_soil_aez.csv"
CLIMATE_FILE = ROOT / "data" / "processed" / "county_climate_yearly.csv"
YIELD_HISTORY_FILE = ROOT / "data" / "processed" / "yield_clean.csv"
COUNTY_CENTROIDS_FILE = ROOT / "data" / "reference" / "county_centroids.csv"
CROP_IMAGE_FILES = {
    "maize.jpg",
    "beans.jpg",
    "potatoes.jpg",
    "sorghum.jpg",
    "millet.jpeg",
    "mungbean.jpeg",
    "cowpea.jpeg",
    "sweetpotatoes.jpeg",
    "cassava.jpeg",
    "wheat.jpeg",
    "rice.jpeg",
    "banana.jpeg",
}
MODEL_FILE = ROOT / "models" / "yield_model.pkl"
RAINFALL_MODEL_FILE = ROOT / "models" / "rainfall_model.pkl"


# Form-facing columns passed to ResidualYieldPipeline.predict().
TEXT_FEATURES = [
    "county",
    "crop",
    "season",
    "agro_ecological_zone",
    "dominant_fao_soil",
]

NUMERIC_FEATURES = [
    "season_rain_mm",
    "mean_temp_c",
    "typical_ph",
]

MODEL_FEATURES = TEXT_FEATURES + NUMERIC_FEATURES

YIELD_CROPS = [
    "Maize",
    "Beans (mixed)",
    "Potato",
    "Sorghum",
    "Millet",
    "Mung bean",
    "Cowpea",
    "Sweet Potatoes",
    "Cassava",
    "Wheat",
    "Rice",
    "Banana",
]

DISEASE_CROPS = YIELD_CROPS

DISEASE_SEASONS = ["Long", "Short", "Annual"]

RAINFALL_SEASONS = {
    "Long": "long_rain_mm",
    "Short": "short_rain_mm",
}


app = Flask(__name__)

app.secret_key = (
    os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
)
app.config["DATABASE"] = os.environ.get(
    "AGRIGUARD_DATABASE",
    str(FRONTEND_DIR / "instance" / "agriguard.sqlite3"),
)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

_initialized_databases = set()
_database_initialization_lock = threading.Lock()

ACCESS_USERNAME = os.environ.get("AGRIGUARD_ACCESS_USERNAME")
ACCESS_PASSWORD = os.environ.get("AGRIGUARD_ACCESS_PASSWORD")

if (ACCESS_USERNAME is None) != (ACCESS_PASSWORD is None):
    raise RuntimeError(
        "Set both AGRIGUARD_ACCESS_USERNAME and AGRIGUARD_ACCESS_PASSWORD."
    )


@app.before_request
def require_tunnel_authentication():
    if ACCESS_USERNAME is None or ACCESS_PASSWORD is None:
        return None

    credentials = request.authorization

    if (
        credentials is not None
        and hmac.compare_digest(
            credentials.username or "",
            ACCESS_USERNAME,
        )
        and hmac.compare_digest(
            credentials.password or "",
            ACCESS_PASSWORD,
        )
    ):
        return None

    response = app.response_class(
        "Authentication required",
        status=401,
    )

    response.headers["WWW-Authenticate"] = (
        'Basic realm="AgriguardKE demo"'
    )

    return response


def get_db():
    if "db" not in g:
        database_path = Path(current_app.config["DATABASE"])
        database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        database_key = str(database_path.resolve())
        if database_key not in _initialized_databases:
            with _database_initialization_lock:
                if database_key not in _initialized_databases:
                    connection.executescript(
                        """
                        CREATE TABLE IF NOT EXISTS users (
                            id INTEGER PRIMARY KEY,
                            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                            password_hash TEXT NOT NULL,
                            role TEXT NOT NULL
                                CHECK (role IN ('farmer', 'agricultural_officer')),
                            created_at TEXT NOT NULL
                        );

                        CREATE TABLE IF NOT EXISTS predictions (
                            id INTEGER PRIMARY KEY,
                            user_id INTEGER NOT NULL REFERENCES users(id)
                                ON DELETE CASCADE,
                            kind TEXT NOT NULL
                                CHECK (kind IN ('yield', 'disease')),
                            input_data TEXT NOT NULL,
                            result_data TEXT NOT NULL,
                            created_at TEXT NOT NULL
                        );

                        CREATE INDEX IF NOT EXISTS
                            idx_predictions_user_created
                        ON predictions (user_id, created_at DESC);
                        """
                    )
                    _initialized_databases.add(database_key)
        g.db = connection

    return g.db


@app.teardown_appcontext
def close_db(_error=None):
    database = g.pop("db", None)
    if database is not None:
        database.close()


def csrf_token():
    token = session.get("_csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


app.jinja_env.globals["csrf_token"] = csrf_token


def valid_csrf_token():
    expected = session.get("_csrf_token", "")
    submitted = request.form.get("csrf_token", "")
    return bool(expected and submitted) and hmac.compare_digest(
        expected,
        submitted,
    )


@app.before_request
def load_user_and_require_login():
    user_id = session.get("user_id")
    g.user = None

    if user_id is not None:
        g.user = get_db().execute(
            "SELECT id, username, role FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if g.user is None:
            session.clear()

    public_endpoints = {
        "home",
        "login",
        "register",
        "static",
        "crop_image",
    }
    if request.endpoint is None or request.endpoint in public_endpoints:
        return None

    if g.user is None:
        flash("Sign in to access the advisory tools.", "warning")
        return redirect(url_for("login"))

    return None


@app.after_request
def prevent_authenticated_page_caching(response):
    if getattr(g, "user", None) is not None:
        response.headers["Cache-Control"] = "no-store"
    return response


def save_prediction(kind, input_data, result_data):
    database = get_db()
    database.execute(
        """
        INSERT INTO predictions
            (user_id, kind, input_data, result_data, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            g.user["id"],
            kind,
            json.dumps(input_data, ensure_ascii=False),
            json.dumps(result_data, ensure_ascii=False),
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
        ),
    )
    database.commit()


def create_prediction_token(kind, input_data, result_data):
    serializer = URLSafeTimedSerializer(
        current_app.secret_key,
        salt="agriguard-prediction-save",
    )
    return serializer.dumps({
        "user_id": g.user["id"],
        "kind": kind,
        "input_data": input_data,
        "result_data": result_data,
    })


@app.route("/save-prediction", methods=["POST"])
def save_prediction_route():
    if not valid_csrf_token():
        abort(400)

    serializer = URLSafeTimedSerializer(
        current_app.secret_key,
        salt="agriguard-prediction-save",
    )
    try:
        snapshot = serializer.loads(
            request.form.get("result_token", ""),
            max_age=3600,
        )
    except BadSignature:
        flash(
            "This result could not be verified or has expired. "
            "Run the advisory again before saving.",
            "warning",
        )
        return redirect(url_for("dashboard"))

    if (
        not isinstance(snapshot, dict)
        or snapshot.get("user_id") != g.user["id"]
        or snapshot.get("kind") not in {"yield", "disease"}
        or not isinstance(snapshot.get("input_data"), dict)
        or not isinstance(snapshot.get("result_data"), dict)
    ):
        abort(400)

    try:
        save_prediction(
            snapshot["kind"],
            snapshot["input_data"],
            snapshot["result_data"],
        )
    except sqlite3.Error:
        current_app.logger.exception("Could not save an advisory result.")
        flash(
            "The result could not be saved. Run the advisory again and retry.",
            "danger",
        )
        endpoint = (
            "yield_prediction"
            if snapshot["kind"] == "yield"
            else "disease_risk"
        )
        return redirect(url_for(endpoint))

    label = (
        "Yield estimate"
        if snapshot["kind"] == "yield"
        else "Disease-risk assessment"
    )
    flash(f"{label} saved to your history.", "success")
    return redirect(url_for("prediction_history"))


@app.cli.command("create-user")
@click.argument("username")
@click.option(
    "--role",
    type=click.Choice(["farmer", "agricultural_officer"]),
    default="agricultural_officer",
    show_default=True,
)
@click.password_option()
def create_user_command(username, role, password):
    """Create an account privately from the server command line."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
        raise click.ClickException(
            "Username must be 3 to 32 letters, numbers, dots, "
            "underscores, or hyphens."
        )
    if len(password) < 10:
        raise click.ClickException("Password must be at least 10 characters.")

    try:
        get_db().execute(
            """
            INSERT INTO users (username, password_hash, role, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                username,
                generate_password_hash(password),
                role,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            ),
        )
        get_db().commit()
    except sqlite3.IntegrityError as exc:
        raise click.ClickException("That username is already in use.") from exc

    click.echo(f"Created {role.replace('_', ' ')} account: {username}")


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        if not valid_csrf_token():
            abort(400)

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT id, username, password_hash, role FROM users "
            "WHERE username = ?",
            (username,),
        ).fetchone()

        if user is None or not check_password_hash(
            user["password_hash"],
            password,
        ):
            flash("Username or password is incorrect.", "danger")
        else:
            session.clear()
            session["user_id"] = user["id"]
            flash(f"Welcome back, {user['username']}.", "success")
            return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(url_for("dashboard"))

    username = ""
    if request.method == "POST":
        if not valid_csrf_token():
            abort(400)

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirmation = request.form.get("confirm_password", "")
        errors = []

        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
            errors.append(
                "Username must be 3 to 32 letters, numbers, dots, "
                "underscores, or hyphens."
            )
        if len(password) < 10:
            errors.append("Password must be at least 10 characters.")
        if password != confirmation:
            errors.append("The passwords do not match.")

        for error in errors:
            flash(error, "danger")

        if not errors:
            try:
                cursor = get_db().execute(
                    """
                    INSERT INTO users
                        (username, password_hash, role, created_at)
                    VALUES (?, ?, 'farmer', ?)
                    """,
                    (
                        username,
                        generate_password_hash(password),
                        datetime.now(timezone.utc).isoformat(
                            timespec="seconds"
                        ),
                    ),
                )
                get_db().commit()
            except sqlite3.IntegrityError:
                flash("That username is already in use.", "danger")
            else:
                session.clear()
                session["user_id"] = cursor.lastrowid
                flash("Your farmer account is ready.", "success")
                return redirect(url_for("dashboard"))

    return render_template("register.html", username=username)


@app.route("/logout", methods=["POST"])
def logout():
    if not valid_csrf_token():
        abort(400)

    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("home"))


@app.route("/prediction-history")
def prediction_history():
    rows = get_db().execute(
        """
        SELECT id, kind, input_data, result_data, created_at
        FROM predictions
        WHERE user_id = ?
        ORDER BY created_at DESC, id DESC
        """,
        (g.user["id"],),
    ).fetchall()
    records = [
        {
            "id": row["id"],
            "kind": row["kind"],
            "inputs": json.loads(row["input_data"]),
            "result": json.loads(row["result_data"]),
            "created_at": row["created_at"],
        }
        for row in rows
    ]
    return render_template("prediction_history.html", records=records)


def load_county_reference():
    """Load county-to-soil/AEZ lookups without inventing fallback values."""

    if not REFERENCE_FILE.exists():
        raise FileNotFoundError(
            f"County reference file not found: {REFERENCE_FILE}"
        )

    reference = pd.read_csv(REFERENCE_FILE)

    required = {
        "county",
        "agro_ecological_zone",
        "dominant_fao_soil",
        "typical_ph",
    }

    missing = required.difference(reference.columns)

    if missing:
        raise ValueError(
            "county_soil_aez.csv is missing required columns: "
            + ", ".join(sorted(missing))
        )

    reference["county"] = (
        reference["county"]
        .astype(str)
        .str.strip()
    )

    return (
        reference
        .drop_duplicates(subset=["county"])
        .sort_values("county")
    )


def load_county_centroids():
    """Load county coordinates for the dashboard weather lookup."""
    if not COUNTY_CENTROIDS_FILE.exists():
        return []

    centroids = pd.read_csv(COUNTY_CENTROIDS_FILE)
    required = {"county", "latitude", "longitude"}

    if required.difference(centroids.columns):
        return []

    return (
        centroids
        .dropna(subset=["county", "latitude", "longitude"])
        .drop_duplicates(subset=["county"])
        .sort_values("county")
        .to_dict("records")
    )


def get_yield_model():
    if not MODEL_FILE.exists():
        return None

    return joblib.load(MODEL_FILE)


def load_yield_history(county, crop, season):
    """Return observed county/crop/season yields from 2020 through this year."""
    if not YIELD_HISTORY_FILE.exists():
        raise FileNotFoundError(
            f"Historical yield data not found: {YIELD_HISTORY_FILE}"
        )

    history = pd.read_csv(YIELD_HISTORY_FILE)
    required = {"admin_1", "product", "season_name", "harvest_year", "yield"}
    missing = required.difference(history.columns)

    if missing:
        raise ValueError(
            "yield_clean.csv is missing required columns: "
            + ", ".join(sorted(missing))
        )

    history = history.loc[
        (history["admin_1"] == county)
        & (history["product"] == crop)
        & (history["season_name"] == season)
    ].copy()
    history["harvest_year"] = pd.to_numeric(
        history["harvest_year"],
        errors="coerce",
    )
    history["yield"] = pd.to_numeric(history["yield"], errors="coerce")
    history = history.dropna(subset=["harvest_year", "yield"])
    current_year = pd.Timestamp.now().year
    available_through = int(
        history.loc[history["harvest_year"] <= current_year, "harvest_year"].max()
    )
    history = history.loc[
        history["harvest_year"].between(2020, current_year)
    ].sort_values("harvest_year")

    return {
        "points": [
            {"year": int(year), "yield": round(float(value), 2)}
            for year, value in zip(history["harvest_year"], history["yield"])
        ],
        "through": available_through,
    }


def load_disease_defaults():
    if not CLIMATE_FILE.exists():
        raise FileNotFoundError(
            f"County climate data not found: {CLIMATE_FILE}"
        )

    climate = pd.read_csv(CLIMATE_FILE)

    rain_columns = {
        "Long": "long_rain_mm",
        "Short": "short_rain_mm",
        "Annual": "annual_rain_mm",
    }

    required = {
        "county",
        "mean_temp_c",
        *rain_columns.values(),
    }

    missing = required.difference(climate.columns)

    if missing:
        raise ValueError(
            "county_climate_yearly.csv is missing required columns: "
            + ", ".join(sorted(missing))
        )

    climate["county"] = (
        climate["county"]
        .astype(str)
        .str.strip()
    )

    averages = climate.groupby("county")[
        ["mean_temp_c", *rain_columns.values()]
    ].mean()

    return {
        county: {
            **{
                season: (
                    None if pd.isna(row[column])
                    else float(row[column])
                )
                for season, column in rain_columns.items()
            },
            "temp": (
                None if pd.isna(row["mean_temp_c"])
                else float(row["mean_temp_c"])
            ),
        }
        for county, row in averages.iterrows()
    }


def predict_rainfall(county, season):
    if not RAINFALL_MODEL_FILE.exists():
        raise FileNotFoundError(
            f"Rainfall model not found: {RAINFALL_MODEL_FILE}"
        )

    bundle = joblib.load(RAINFALL_MODEL_FILE)

    if not isinstance(bundle, dict):
        raise ValueError(
            "rainfall_model.pkl does not contain a valid model bundle."
        )

    models = bundle.get("models")
    features = bundle.get("features")
    drought_ratio = bundle.get("drought_ratio")

    model = (
        models.get(season)
        if isinstance(models, dict)
        else None
    )

    if model is None or not isinstance(features, list):
        raise ValueError(
            f"Rainfall model is missing the {season} season model "
            "or feature list."
        )

    if not 0 < drought_ratio <= 1:
        raise ValueError(
            "Rainfall model has an invalid drought threshold."
        )

    if not CLIMATE_FILE.exists():
        raise FileNotFoundError(
            f"County climate data not found: {CLIMATE_FILE}"
        )

    column = RAINFALL_SEASONS[season]

    climate = pd.read_csv(CLIMATE_FILE)

    required = {"county", "year", column}
    missing = required.difference(climate.columns)

    if missing:
        raise ValueError(
            "county_climate_yearly.csv is missing required columns: "
            + ", ".join(sorted(missing))
        )

    climate["county"] = (
        climate["county"]
        .astype(str)
        .str.strip()
    )

    history = climate.loc[
        climate["county"] == county,
        ["year", column],
    ].copy()

    history["year"] = pd.to_numeric(
        history["year"],
        errors="raise",
    )

    history[column] = pd.to_numeric(
        history[column],
        errors="raise",
    )

    history = (
        history
        .dropna()
        .sort_values("year")
    )

    if len(history) < 5:
        raise ValueError(
            f"At least five years of rainfall history are required for {county}."
        )

    rainfall = history[column]

    usual = float(rainfall.mean())

    if usual <= 0:
        raise ValueError(
            f"No valid rainfall average for {county} in the {season} season."
        )

    values = {
        "last_year": float(rainfall.iloc[-1]),
        "mean_5y": float(rainfall.tail(5).mean()),
        "long_run_mean": usual,
        "temp_anomaly": 0.0,
        "humidity_anomaly": 0.0,
    }

    missing_features = set(features).difference(values)

    if missing_features:
        raise ValueError(
            "Rainfall model has unsupported features: "
            + ", ".join(sorted(missing_features))
        )

    prediction = float(
        model.predict(
            pd.DataFrame([values], columns=features)
        )[0]
    )

    if not pd.notna(prediction) or prediction < 0:
        raise ValueError(
            "Rainfall model returned an invalid negative "
            "or non-finite estimate."
        )

    threshold = usual * float(drought_ratio)

    return {
        "rain": round(prediction, 1),
        "average": round(usual, 1),
        "threshold": round(threshold, 1),
        "drought": prediction < threshold,
        "year": int(history["year"].iloc[-1]) + 1,
        "history_end": int(history["year"].iloc[-1]),
    }


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/cropimages/<path:filename>")
def crop_image(filename):
    if filename not in CROP_IMAGE_FILES:
        abort(404)

    mimetype = "image/png" if filename == "potatoes.jpg" else "image/jpeg"
    return send_from_directory(
        FRONTEND_DIR / "cropimages",
        filename,
        mimetype=mimetype,
    )


@app.route("/dashboard")
def dashboard():
    model_ready = MODEL_FILE.exists()

    return render_template(
        "dashboard.html",
        model_ready=model_ready,
        dashboard_counties=load_county_centroids(),
    )


@app.route("/yield-prediction", methods=["GET", "POST"])
def yield_prediction():
    try:
        counties = load_county_reference()["county"].tolist()

    except (
        FileNotFoundError,
        ValueError,
        pd.errors.ParserError,
    ) as exc:
        counties = []

        flash(
            f"County reference data could not be loaded: {exc}",
            "danger",
        )

    try:
        defaults = load_disease_defaults()

    except (
        FileNotFoundError,
        ValueError,
        pd.errors.ParserError,
    ) as exc:
        defaults = {}

        flash(
            f"County climate defaults could not be loaded: {exc}",
            "danger",
        )

    result = None
    submitted = None
    result_token = None

    if request.method == "POST":
        if not valid_csrf_token():
            abort(400)

        submitted = {
            "county": request.form.get("county", "").strip(),
            "crop": request.form.get("crop", "").strip(),
            "season": request.form.get("season", "").strip(),
            "season_rain_mm": request.form.get(
                "season_rain_mm", ""
            ).strip(),
            "mean_temp_c": request.form.get(
                "mean_temp_c", ""
            ).strip(),
        }

        errors = []

        if submitted["county"] not in counties:
            errors.append(
                "Select a county available in the county reference dataset."
            )

        if submitted["crop"] not in YIELD_CROPS:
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
                errors.append(
                    f"{label} must be a number between "
                    f"{minimum} and {maximum}."
                )

        if errors:
            for error in errors:
                flash(error, "danger")

        else:
            county_row = (
                load_county_reference()
                .loc[
                    lambda df: df["county"] == submitted["county"]
                ]
                .iloc[0]
            )

            try:
                typical_ph = float(county_row["typical_ph"])

                if pd.isna(typical_ph):
                    raise ValueError

            except (TypeError, ValueError):
                flash(
                    "The selected county has no valid typical_ph "
                    "value in the reference dataset.",
                    "danger",
                )

                return render_template(
                    "yield_prediction.html",
                    counties=counties,
                    crops=YIELD_CROPS,
                    defaults=defaults,
                    result=None,
                    submitted=submitted,
                    result_token=None,
                )

            model_input = pd.DataFrame(
                [{
                    "county": submitted["county"],
                    "crop": submitted["crop"],
                    "season": submitted["season"],
                    "agro_ecological_zone": str(
                        county_row["agro_ecological_zone"]
                    ),
                    "dominant_fao_soil": str(
                        county_row["dominant_fao_soil"]
                    ),
                    "season_rain_mm": numeric_values[
                        "season_rain_mm"
                    ],
                    "mean_temp_c": numeric_values["mean_temp_c"],
                    "typical_ph": typical_ph,
                }],
                columns=MODEL_FEATURES,
            )

            model = get_yield_model()

            if model is None:
                result = {
                    "status": "placeholder",
                    "message": (
                        "Yield model not trained yet. This is a "
                        "placeholder state, not a prediction."
                    ),
                    "yield_t_ha": None,
                    "agro_ecological_zone": county_row[
                        "agro_ecological_zone"
                    ],
                    "dominant_fao_soil": county_row[
                        "dominant_fao_soil"
                    ],
                    "typical_ph": typical_ph,
                }

            else:
                prediction = float(
                    model.predict(model_input)[0]
                )

                key = (
                    submitted["county"],
                    submitted["crop"],
                    submitted["season"],
                )

                has_history = key in model.stats_.index

                if submitted["crop"] == "Maize":
                    basis = (
                        "Model forecast"
                        if has_history
                        else "Model forecast (no past record "
                             "for this county and season)"
                    )

                else:
                    basis = (
                        "Historical county average"
                        if has_history
                        else "All-county average "
                             "(no record for this county and season)"
                    )

                result = {
                    "status": "model",
                    "basis": basis,
                    "yield_t_ha": round(prediction, 2),
                    "agro_ecological_zone": county_row[
                        "agro_ecological_zone"
                    ],
                    "dominant_fao_soil": county_row[
                        "dominant_fao_soil"
                    ],
                    "typical_ph": typical_ph,
                }

                try:
                    history = load_yield_history(
                        submitted["county"],
                        submitted["crop"],
                        submitted["season"],
                    )
                    result["history"] = history["points"]
                    result["history_through"] = history["through"]
                    if history["points"]:
                        latest = history["points"][-1]
                        observed = latest["yield"]
                        if observed > 0:
                            difference = abs(result["yield_t_ha"] - observed)
                            result["comparison"] = {
                                "year": latest["year"],
                                "yield_t_ha": observed,
                                "score": round(max(0, 100 * (1 - difference / observed))),
                                "difference_pct": round(100 * difference / observed, 1),
                                "direction": (
                                    "above" if result["yield_t_ha"] > observed
                                    else "below" if result["yield_t_ha"] < observed
                                    else "matches"
                                ),
                            }
                except (
                    FileNotFoundError,
                    ValueError,
                    TypeError,
                    pd.errors.ParserError,
                ) as exc:
                    result["history"] = []
                    flash(
                        f"Historical yield data could not be loaded: {exc}",
                        "warning",
                    )

    if result is not None and result.get("status") == "model":
        result_token = create_prediction_token("yield", submitted, result)

    return render_template(
        "yield_prediction.html",
        counties=counties,
        crops=YIELD_CROPS,
        defaults=defaults,
        result=result,
        submitted=submitted,
        result_token=result_token,
    )


@app.route("/rainfall-drought", methods=["GET", "POST"])
def rainfall_drought():
    try:
        counties = load_county_reference()["county"].tolist()

    except (
        FileNotFoundError,
        ValueError,
        pd.errors.ParserError,
    ) as exc:
        counties = []

        flash(
            f"County reference data could not be loaded: {exc}",
            "danger",
        )

    seasons = list(RAINFALL_SEASONS)

    form = None
    result = None

    if request.method == "POST":
        if not valid_csrf_token():
            abort(400)

        form = {
            "county": request.form.get("county", "").strip(),
            "season": request.form.get("season", "").strip(),
        }

        errors = []

        if form["county"] not in counties:
            errors.append(
                "Select a county available in the county reference dataset."
            )

        if form["season"] not in seasons:
            errors.append("Select Long or Short rains.")

        if errors:
            for error in errors:
                flash(error, "danger")

        else:
            try:
                result = predict_rainfall(
                    form["county"],
                    form["season"],
                )

            except (
                FileNotFoundError,
                ValueError,
                pd.errors.ParserError,
            ) as exc:
                flash(
                    f"Rainfall estimate could not be calculated: {exc}",
                    "danger",
                )

    return render_template(
        "rainfall.html",
        counties=counties,
        seasons=seasons,
        form=form,
        result=result,
    )


@app.route("/disease-risk", methods=["GET", "POST"])
def disease_risk():
    try:
        counties = load_county_reference()["county"].tolist()
        defaults = load_disease_defaults()

    except (
        FileNotFoundError,
        ValueError,
        pd.errors.ParserError,
    ) as exc:
        counties = []
        defaults = {}

        flash(
            f"Disease risk inputs could not be loaded: {exc}",
            "danger",
        )

    form = None
    result = None
    result_token = None

    if request.method == "POST":
        if not valid_csrf_token():
            abort(400)

        form = {
            "county": request.form.get("county", "").strip(),
            "crop": request.form.get("crop", "").strip(),
            "season": request.form.get("season", "").strip(),
            "rain_mm": request.form.get("rain_mm", "").strip(),
            "temp_c": request.form.get("temp_c", "").strip(),
        }

        errors = []

        if form["county"] not in counties:
            errors.append(
                "Select a county available in the county reference dataset."
            )

        if form["crop"] not in DISEASE_CROPS:
            errors.append("Select a supported crop.")

        if form["season"] not in DISEASE_SEASONS:
            errors.append("Select a valid season.")

        numeric_values = {}

        for field, label, minimum, maximum in [
            ("rain_mm", "Expected season rainfall", 0, 5000),
            ("temp_c", "Mean temperature", -5, 55),
        ]:
            try:
                value = float(form[field])

                if not minimum <= value <= maximum:
                    raise ValueError

                numeric_values[field] = value

            except (TypeError, ValueError):
                errors.append(
                    f"{label} must be a number between "
                    f"{minimum} and {maximum}."
                )

        if errors:
            for error in errors:
                flash(error, "danger")

        else:
            try:
                assessment = assess_disease_risk(
                    form["county"],
                    form["crop"],
                    form["season"],
                    numeric_values["rain_mm"],
                    numeric_values["temp_c"],
                )
                result = {
                    "rain": numeric_values["rain_mm"],
                    "temp": numeric_values["temp_c"],
                    "items": assessment["items"],
                    "counts": assessment["counts"],
                    "model_used": assessment["model_used"],
                }

            except (
                FileNotFoundError,
                ValueError,
                pd.errors.ParserError,
            ) as exc:
                flash(
                    f"Disease risk could not be assessed: {exc}",
                    "danger",
                )

    if result is not None:
        result_token = create_prediction_token("disease", form, result)

    return render_template(
        "disease.html",
        counties=counties,
        crops=DISEASE_CROPS,
        seasons=DISEASE_SEASONS,
        defaults=defaults,
        form=form,
        result=result,
        result_token=result_token,
    )


if __name__ == "__main__":
    app.run(
        debug=False,
        host="127.0.0.1",
        port=int(os.environ.get("PORT", "5000")),
    )
