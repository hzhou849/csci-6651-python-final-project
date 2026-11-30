"""
get_transaction(txn_id)

Returns one cash transaction as a dict, or None if there's none with that id:
    {"txn_id", "account_id", "position_id", "txn_type", "amount", "txn_time"}

    txn = get_transaction(3)
    if txn:
        print(txn["txn_type"], txn["amount"])

- txn_type is "DEPOSIT", "WITHDRAW", "BUY" or "SELL".
- amount is positive for money in and negative for money out.
- position_id is None for DEPOSIT / WITHDRAW.
"""

from decimal import Decimal

from django.test import TestCase

from polls.services import (
    buy_stock,
    create_account,
    get_all_transactions,
    get_transaction,
)


class GetTransactionTest(TestCase):

    def setUp(self):
        self.account_id = create_account("Main", "USD", initial_deposit=500)["account_id"]

    def test_returns_a_buy_transaction_linked_to_its_position(self):
        position_id = buy_stock(self.account_id, "NASDAQ:AMZN", 2, 100)["position"]["position_id"]
        txn_id = get_all_transactions(txn_type="BUY")[0]["txn_id"]

        txn = get_transaction(txn_id)

        self.assertEqual(txn["txn_id"], txn_id)
        self.assertEqual(txn["account_id"], self.account_id)
        self.assertEqual(txn["position_id"], position_id)
        self.assertEqual(txn["txn_type"], "BUY")
        self.assertEqual(txn["amount"], Decimal("-200"))  # money out is negative
        self.assertIsNotNone(txn["txn_time"])

    def test_returns_a_deposit_with_no_position(self):
        txn_id = get_all_transactions(txn_type="DEPOSIT")[0]["txn_id"]

        txn = get_transaction(txn_id)

        self.assertEqual(txn["txn_type"], "DEPOSIT")
        self.assertEqual(txn["amount"], Decimal("500.00"))
        self.assertIsNone(txn["position_id"])

    def test_matches_what_get_all_transactions_returns(self):
        listed = get_all_transactions()[0]
        self.assertEqual(get_transaction(listed["txn_id"]), listed)

    def test_returns_none_when_the_transaction_does_not_exist(self):
        self.assertIsNone(get_transaction(999999))
