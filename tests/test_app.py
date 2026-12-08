import unittest
from unittest.mock import patch

from nextask import create_app
from tests.fake_mongo import Client


class AppFlowTests(unittest.TestCase):
    def setUp(self):
        self.mongo = Client()
        with patch("nextask.MongoClient", return_value=self.mongo):
            app = create_app(
                {
                    "TESTING": True,
                    "SECRET_KEY": "unit-test-key",
                    "MONGODB_URI": "mongodb://test",
                    "ADMIN_USERNAME": "owner",
                    "ADMIN_PASSWORD": "this-is-a-test-password",
                    "WTF_CSRF_ENABLED": False,
                }
            )
        self.client = app.test_client()

    def sign_in(self):
        response = self.client.post(
            "/login",
            data={"username": "owner", "password": "this-is-a-test-password"},
        )
        self.assertEqual(response.status_code, 302)

    def test_owner_auth_and_transaction_create_edit_delete(self):
        response = self.client.get("/transactions")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.location)

        self.sign_in()
        response = self.client.post(
            "/transactions",
            data={
                "title": "Lunch",
                "kind": "Debit",
                "amount": "18.25",
                "category": "Food",
                "date": "2026-12-08",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Lunch", response.data)

        transaction = self.mongo.database.transactions.documents[0]
        record_id = str(transaction["_id"])
        response = self.client.post(
            f"/transactions/{record_id}/edit",
            data={
                "title": "Dinner",
                "kind": "Credit",
                "amount": "42.50",
                "category": "Refund",
                "date": "2026-12-08",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Dinner", response.data)

        response = self.client.post(f"/transactions/{record_id}/delete", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.mongo.database.transactions.count_documents({}), 0)

    def test_login_rejects_external_redirect_target(self):
        response = self.client.post(
            "/login?next=https://example.com",
            data={"username": "owner", "password": "this-is-a-test-password"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/")

    def test_removed_modules_are_not_reachable_or_linked(self):
        self.sign_in()
        for path in ("/tasks", "/reminders", "/projects"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 404)

        for path in ("/", "/transactions", "/calendar", "/notes"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(b"Tasks", response.data)
            self.assertNotIn(b"Reminders", response.data)
            self.assertNotIn(b"Work projects", response.data)

    def test_static_assets_are_available(self):
        response = self.client.get("/static/css/build.css")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"--paper:", response.data)
        response.close()
        response = self.client.get("/static/js/app.js")
        self.assertEqual(response.status_code, 200)
        response.close()

    def test_invalid_timezone_is_reported_without_server_error(self):
        self.sign_in()
        response = self.client.post(
            "/settings",
            data={"currency": "USD", "timezone": "/"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"valid IANA timezone", response.data)
        self.assertIsNone(self.mongo.database.settings.find_one({"_id": "owner"}))

    def test_all_current_modules_render(self):
        self.sign_in()
        for module in ("transactions", "budgets", "goals", "accounts", "calendar", "notes"):
            with self.subTest(module=module):
                response = self.client.get(f"/{module}")
                self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
