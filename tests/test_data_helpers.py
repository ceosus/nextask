import unittest
from datetime import date
from decimal import Decimal

from flask import Flask
from bson.decimal128 import Decimal128

from nextask.views import MODULES, parse_fields, period_bounds, search_query


class DataHelpersTests(unittest.TestCase):
    def parse(self, module, data):
        app = Flask(__name__)
        with app.test_request_context("/", method="POST", data=data):
            return parse_fields(MODULES[module])

    def test_transaction_amount_is_stored_as_decimal128(self):
        record = self.parse(
            "transactions",
            {
                "title": "Groceries",
                "kind": "Debit",
                "amount": "18.25",
                "category": "Food",
                "date": "2026-12-08",
            },
        )
        self.assertEqual(record["amount"], Decimal128(Decimal("18.25")))

    def test_credit_card_account_can_have_negative_balance(self):
        record = self.parse(
            "accounts",
            {"name": "Card", "kind": "Credit", "balance": "-42.75"},
        )
        self.assertEqual(record["balance"], Decimal128(Decimal("-42.75")))

    def test_invalid_money_is_rejected(self):
        for amount in ("-1.00", "NaN", "not-money", "999999999999999999999999999999999.00"):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                self.parse(
                    "transactions",
                    {
                        "title": "Test",
                        "kind": "Debit",
                        "amount": amount,
                        "category": "Other",
                        "date": "2026-12-08",
                    },
                )

    def test_date_and_select_values_are_validated(self):
        with self.assertRaisesRegex(ValueError, "valid date"):
            self.parse(
                "transactions",
                {
                    "title": "Test",
                    "kind": "Debit",
                    "amount": "1.00",
                    "category": "Other",
                    "date": "not-a-date",
                },
            )
        with self.assertRaisesRegex(ValueError, "valid movement"):
            self.parse(
                "transactions",
                {
                    "title": "Test",
                    "kind": "Transfer",
                    "amount": "1.00",
                    "category": "Other",
                    "date": "2026-12-08",
                },
            )

    def test_search_treats_user_text_as_literal(self):
        query = search_query(MODULES["notes"], "idea.*", "")
        self.assertEqual(
            query["$and"][0]["$or"][0]["title"]["$regex"],
            r"idea\.\*",
        )

    def test_calendar_period_ranges_cover_day_week_and_month(self):
        anchor = date(2026, 12, 8)
        self.assertEqual(period_bounds("day", anchor), ("2026-12-08", "2026-12-09"))
        self.assertEqual(period_bounds("week", anchor), ("2026-12-07", "2026-12-14"))
        self.assertEqual(period_bounds("month", anchor), ("2026-12-01", "2027-01-01"))

    def test_event_end_must_be_after_start(self):
        with self.assertRaisesRegex(ValueError, "after the start"):
            self.parse(
                "calendar",
                {
                    "title": "Appointment",
                    "start": "2026-12-08T15:00",
                    "end": "2026-12-08T14:00",
                    "category": "Personal",
                },
            )


if __name__ == "__main__":
    unittest.main()
