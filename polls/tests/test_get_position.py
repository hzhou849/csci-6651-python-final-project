"""
get_position(account_id, ticker_id)

Returns what an account holds of one stock, or None if it holds none:
    {"account_id", "ticker_id", "quantity", "average_price", "total_cost",
     "opened_at", "updated_at"}

    position = get_position(1, "AMZN")
    if position is None:
        print("account 1 doesn't hold AMZN")
    else:
        print(position["quantity"], "shares @", position["average_price"])

There is no position id: a position is found by its account and ticker.

Raises ValueError if ticker_id isn't a valid ticker.
"""

from decimal import Decimal

from django.test import TestCase

from polls.services import buy_stock, create_account, get_position, sell_stock


class GetPositionTest(TestCase):

    def setUp(self):
        self.account_id = create_account("Main", initial_deposit=5000)["account_id"]

    def test_returns_what_the_account_holds_of_the_stock(self):
        buy_stock(self.account_id, "AMZN", 10, 100)
        buy_stock(self.account_id, "AMZN", 5, 130)

        position = get_position(self.account_id, "AMZN")

        self.assertEqual(position["account_id"], self.account_id)
        self.assertEqual(position["ticker_id"], "AMZN")
        self.assertEqual(position["quantity"], 15)
        self.assertEqual(position["average_price"], Decimal("110.0000"))
        self.assertEqual(position["total_cost"], Decimal("1650.00"))

    def test_matches_what_buy_stock_returned(self):
        bought = buy_stock(self.account_id, "AMZN", 2, 100)["position"]
        self.assertEqual(get_position(self.account_id, "AMZN"), bought)

    def test_ticker_case_does_not_matter(self):
        buy_stock(self.account_id, "AMZN", 1, 100)
        self.assertEqual(get_position(self.account_id, "amzn")["quantity"], 1)

    def test_returns_none_for_a_stock_the_account_does_not_hold(self):
        buy_stock(self.account_id, "AMZN", 1, 100)
        self.assertIsNone(get_position(self.account_id, "IBM"))

    def test_returns_none_after_every_share_is_sold(self):
        buy_stock(self.account_id, "AMZN", 2, 100)
        sell_stock(self.account_id, "AMZN", 2, 110)
        self.assertIsNone(get_position(self.account_id, "AMZN"))

    def test_returns_none_for_an_unknown_account(self):
        self.assertIsNone(get_position(999999, "AMZN"))

    def test_bad_ticker_raises_value_error(self):
        with self.assertRaises(ValueError):
            get_position(self.account_id, "NASDAQ:AMZN")
