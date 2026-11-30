"""
get_position(position_id)

Returns one position as a dict, or None if there's no position with that id:
    {"position_id", "stock_id", "account_id", "side", "quantity",
     "entry_price", "entry_time", "square_off_price", "square_off_time", "status"}

    position = get_position(5)
    if position and position["status"] == "OPEN":
        print("still holding", position["quantity"], "shares")
"""

from decimal import Decimal

from django.test import TestCase

from polls.services import buy_stock, create_account, get_position, square_off_position


class GetPositionTest(TestCase):

    def setUp(self):
        self.account_id = create_account("Main", "USD", initial_deposit=1000)["account_id"]

    def test_returns_an_open_position(self):
        created = buy_stock(self.account_id, "NASDAQ:AMZN", 2, 100)["position"]

        position = get_position(created["position_id"])

        self.assertEqual(position, created)
        self.assertEqual(position["status"], "OPEN")

    def test_returns_a_closed_position_with_its_square_off_details(self):
        position_id = buy_stock(self.account_id, "NASDAQ:AMZN", 2, 100)["position"]["position_id"]
        square_off_position(position_id, 110)

        position = get_position(position_id)

        self.assertEqual(position["status"], "CLOSED")
        self.assertEqual(position["square_off_price"], Decimal("110.00"))
        self.assertIsNotNone(position["square_off_time"])

    def test_returns_none_when_the_position_does_not_exist(self):
        self.assertIsNone(get_position(999999))
