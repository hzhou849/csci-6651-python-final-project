"""
get_transaction(txn_id)

Returns one cash transaction as a dict, or None if there's none with that id:
    {"txn_id", "account_id", "txn_type", "amount", "txn_time",
     "ticker_id", "quantity", "price", "realized_pnl"}

    txn = get_transaction(3)
    if txn:
        print(txn["txn_type"], txn["amount"])

- txn_type is "DEPOSIT", "WITHDRAW", "BUY" or "SELL".
- amount is positive for money in and negative for money out.
- ticker_id, quantity and price are only filled in for BUY / SELL.
- realized_pnl is only filled in for SELL.
"""

from decimal import Decimal

from django.test import TestCase

from polls.services import (
    buy_stock,
    create_account,
    get_all_transactions,
    get_transaction,
    sell_stock,
)


class GetTransactionTest(TestCase):

    def setUp(self):
        self.account_id = create_account("Main", initial_deposit=500)["account_id"]

    def test_returns_a_buy_with_its_trade_details(self):
        buy_stock(self.account_id, "AMZN", 2, 100)
        txn_id = get_all_transactions(txn_type="BUY")[0]["txn_id"]

        txn = get_transaction(txn_id)

        self.assertEqual(txn["txn_id"], txn_id)
        self.assertEqual(txn["account_id"], self.account_id)
        self.assertEqual(txn["txn_type"], "BUY")
        self.assertEqual(txn["amount"], Decimal("-200"))  # money out is negative
        self.assertEqual(txn["ticker_id"], "AMZN")
        self.assertEqual(txn["quantity"], 2)
        self.assertEqual(txn["price"], Decimal("100.00"))
        self.assertIsNone(txn["realized_pnl"])
        self.assertIsNotNone(txn["txn_time"])

    def test_returns_a_sell_with_its_profit(self):
        buy_stock(self.account_id, "AMZN", 2, 100)
        sell_stock(self.account_id, "AMZN", 2, 115)
        txn_id = get_all_transactions(txn_type="SELL")[0]["txn_id"]

        txn = get_transaction(txn_id)

        self.assertEqual(txn["amount"], Decimal("230"))  # money in is positive
        self.assertEqual(txn["realized_pnl"], Decimal("30.00"))

    def test_returns_a_deposit_with_no_trade_details(self):
        txn_id = get_all_transactions(txn_type="DEPOSIT")[0]["txn_id"]

        txn = get_transaction(txn_id)

        self.assertEqual(txn["txn_type"], "DEPOSIT")
        self.assertEqual(txn["amount"], Decimal("500.00"))
        self.assertIsNone(txn["ticker_id"])
        self.assertIsNone(txn["quantity"])
        self.assertIsNone(txn["price"])

    def test_matches_what_get_all_transactions_returns(self):
        listed = get_all_transactions()[0]
        self.assertEqual(get_transaction(listed["txn_id"]), listed)

    def test_returns_none_when_the_transaction_does_not_exist(self):
        self.assertIsNone(get_transaction(999999))
