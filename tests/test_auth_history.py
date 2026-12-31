from contextlib import closing
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from agriguardke_frontend.app import app


class AuthenticationAndHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "test.sqlite3"
        self.original_config = {
            key: app.config[key]
            for key in ("DATABASE", "TESTING", "SECRET_KEY")
        }
        app.config.update(
            DATABASE=str(self.database_path),
            TESTING=True,
            SECRET_KEY="test-session-secret",
        )
        self.client = app.test_client()

    def tearDown(self):
        app.config.update(self.original_config)
        self.temp_dir.cleanup()

    def csrf_token(self, client, path):
        response = client.get(path)
        self.assertEqual(response.status_code, 200)
        match = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            response.data,
        )
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def result_token(self, response):
        match = re.search(
            rb'name="result_token" value="([^"]+)"',
            response.data,
        )
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def register_farmer(self, client, username):
        token = self.csrf_token(client, "/register")
        response = client.post(
            "/register",
            data={
                "csrf_token": token,
                "username": username,
                "password": "field-notes-2026",
                "confirm_password": "field-notes-2026",
            },
        )
        self.assertEqual(response.status_code, 302)
        return response

    def save_disease_result(self, client):
        token = self.csrf_token(client, "/disease-risk")
        form_data = {
            "csrf_token": token,
            "county": "Nairobi",
            "crop": "Maize",
            "season": "Long",
            "rain_mm": "600",
            "temp_c": "22",
        }
        assessment = {
            "items": [
                {
                    "disease": "Fall armyworm",
                    "level": "Medium",
                    "advice": "Monitor the crop.",
                }
            ],
            "counts": {"High": 0, "Medium": 1, "Low": 0},
            "model_used": False,
        }
        with (
            patch(
                "agriguardke_frontend.app.load_county_reference",
                return_value=pd.DataFrame({"county": ["Nairobi"]}),
            ),
            patch(
                "agriguardke_frontend.app.load_disease_defaults",
                return_value={},
            ),
            patch(
                "agriguardke_frontend.app.assess_disease_risk",
                return_value=assessment,
            ) as assess,
        ):
            result = client.post(
                "/disease-risk",
                data={**form_data, "action": "assess"},
            )
            self.assertEqual(result.status_code, 200)
            self.assertIn(b"Save to history", result.data)
            result_token = self.result_token(result)

            with closing(sqlite3.connect(self.database_path)) as database:
                count_before_save = database.execute(
                    "SELECT COUNT(*) FROM predictions"
                ).fetchone()[0]
            self.assertEqual(count_before_save, 0)

            saved = client.post(
                "/save-prediction",
                data={
                    "csrf_token": token,
                    "result_token": result_token,
                },
                follow_redirects=True,
            )
            self.assertEqual(saved.status_code, 200)
            self.assertIn(b"Disease-risk assessment saved to your history.", saved.data)
            self.assertEqual(assess.call_count, 1)

        with closing(sqlite3.connect(self.database_path)) as database:
            return database.execute(
                "SELECT COUNT(*) FROM predictions"
            ).fetchone()[0]

    def test_advisory_pages_redirect_to_login_without_a_session(self):
        for path in (
            "/dashboard",
            "/yield-prediction",
            "/rainfall-drought",
            "/disease-risk",
            "/prediction-history",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response.headers["Location"], "/login")

    def test_home_feature_links_lead_to_login(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.data.count(b'href="/login"'), 8)
        self.assertNotIn(b'href="/yield-prediction"', response.data)
        self.assertNotIn(b'href="/rainfall-drought"', response.data)
        self.assertNotIn(b'href="/disease-risk"', response.data)

    def test_public_registration_creates_a_farmer_with_a_password_hash(self):
        self.register_farmer(self.client, "field.user")

        with closing(sqlite3.connect(self.database_path)) as database:
            user = database.execute(
                "SELECT username, password_hash, role FROM users"
            ).fetchone()

        self.assertEqual(user[0], "field.user")
        from werkzeug.security import check_password_hash

        self.assertTrue(check_password_hash(user[1], "field-notes-2026"))
        self.assertNotEqual(user[1], "field-notes-2026")
        self.assertEqual(user[2], "farmer")

    def test_results_are_saved_only_after_the_user_requests_it(self):
        self.register_farmer(self.client, "farmer.one")

        self.assertEqual(self.save_disease_result(self.client), 1)

    def test_yield_result_snapshot_is_shown_from_saved_history(self):
        self.register_farmer(self.client, "farmer.one")
        token = self.csrf_token(self.client, "/yield-prediction")
        form_data = {
            "csrf_token": token,
            "county": "Nairobi",
            "crop": "Maize",
            "season": "Long",
            "season_rain_mm": "600",
            "mean_temp_c": "22",
        }

        class FakeModel:
            stats_ = type("Stats", (), {"index": [("Nairobi", "Maize", "Long")]})()

            def predict(self, _model_input):
                return [2.0]

        with (
            patch(
                "agriguardke_frontend.app.load_county_reference",
                return_value=pd.DataFrame(
                    {
                        "county": ["Nairobi"],
                        "agro_ecological_zone": ["Highlands"],
                        "dominant_fao_soil": ["Nitisols"],
                        "typical_ph": [6.2],
                    }
                ),
            ),
            patch(
                "agriguardke_frontend.app.load_disease_defaults",
                return_value={},
            ),
            patch(
                "agriguardke_frontend.app.get_yield_model",
                return_value=FakeModel(),
            ) as get_model,
            patch(
                "agriguardke_frontend.app.load_yield_history",
                return_value={
                    "points": [{"year": 2024, "yield": 2.5}],
                    "through": 2024,
                },
            ),
        ):
            result = self.client.post(
                "/yield-prediction",
                data={**form_data, "action": "predict"},
            )
            self.assertEqual(result.status_code, 200)
            self.assertIn(b"Save to history", result.data)
            result_token = self.result_token(result)
            with closing(sqlite3.connect(self.database_path)) as database:
                count_before_save = database.execute(
                    "SELECT COUNT(*) FROM predictions"
                ).fetchone()[0]
            self.assertEqual(count_before_save, 0)

            saved = self.client.post(
                "/save-prediction",
                data={
                    "csrf_token": token,
                    "result_token": result_token,
                },
                follow_redirects=True,
            )

        self.assertEqual(saved.status_code, 200)
        self.assertIn(b"2.0 t/ha", saved.data)
        self.assertIn(b"80<span>%</span>", saved.data)
        self.assertIn(b"history-chart-", saved.data)
        self.assertEqual(get_model.call_count, 1)

    def test_history_is_scoped_to_the_signed_in_user(self):
        self.register_farmer(self.client, "farmer.one")
        self.assertEqual(self.save_disease_result(self.client), 1)

        second_client = app.test_client()
        self.register_farmer(second_client, "farmer.two")
        history = second_client.get("/prediction-history")

        self.assertEqual(history.status_code, 200)
        self.assertIn(b"No saved results.", history.data)
        self.assertNotIn(b"Fall armyworm", history.data)

    def test_login_and_logout_manage_the_user_session(self):
        self.register_farmer(self.client, "field.user")
        logout_token = self.csrf_token(self.client, "/dashboard")
        signed_out = self.client.post(
            "/logout",
            data={"csrf_token": logout_token},
        )
        self.assertEqual(signed_out.status_code, 302)
        self.assertEqual(self.client.get("/dashboard").status_code, 302)

        login_token = self.csrf_token(self.client, "/login")
        signed_in = self.client.post(
            "/login",
            data={
                "csrf_token": login_token,
                "username": "field.user",
                "password": "field-notes-2026",
            },
            follow_redirects=True,
        )

        self.assertEqual(signed_in.status_code, 200)
        self.assertIn(b"Farm advisory dashboard", signed_in.data)
        self.assertEqual(signed_in.headers["Cache-Control"], "no-store")

    def test_officer_accounts_are_created_by_the_private_cli(self):
        runner = app.test_cli_runner()
        result = runner.invoke(
            args=[
                "create-user",
                "officer.one",
                "--role",
                "agricultural_officer",
            ],
            input="officer-password-2026\nofficer-password-2026\n",
        )

        self.assertEqual(result.exit_code, 0, result.output)
        with closing(sqlite3.connect(self.database_path)) as database:
            role = database.execute(
                "SELECT role FROM users WHERE username = ?",
                ("officer.one",),
            ).fetchone()[0]
        self.assertEqual(role, "agricultural_officer")


if __name__ == "__main__":
    unittest.main()
