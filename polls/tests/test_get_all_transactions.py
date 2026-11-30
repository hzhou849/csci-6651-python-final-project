"""
get_all_transactions(account_id=None, txn_type=None)

Returns cash transactions as a list of dicts, newest first.
Both filters are optional and can be combined.

    get_all_transactions()                                  # everything
    get_all_transactions(account_id=1)                      # one account's history
    get_all_transactions(txn_type="DEPOSIT")                # one type (case doesn't matter)
    get_all_transactions(account_id=1, txn_type="deposit")

Each dict: {"txn_id", "account_id", "position_id", "txn_type", "amount", "txn_time"}
  - amount: + money in, - money out
  - position_id: None for DEPOSIT / WITHDRAW

Raises ValueError if txn_type isn't DEPOSIT, WITHDRAW, BUY or SELL.
"""

from decimal import Decimal

from django.test import TestCase

from polls.services import (
    buy_stock,
    create_account,
    deposit,
    get_all_transactions,
)


class GetAllTransactionsTest(TestCase):
    """
    Every test starts with:
      - Main account:  DEPOSIT +1000, DEPOSIT +25, BUY -200 (2 AMZN at 100)
      - Other account: DEPOSIT +50
    """

    def setUp(self):
        self.main_id = create_account("Main", "USD", initial_deposit=1000)["account_id"]
        self.other_id = create_account("Other", "USD", initial_deposit=50)["account_id"]
        deposit(self.main_id, 25)
        self.position_id = buy_stock(self.main_id, "NASDAQ:AMZN", 2, 100)["position"]["position_id"]

    def test_returns_every_transaction_newest_first(self):
        txns = get_all_transactions()

        self.assertEqual(len(txns), 4)
        self.assertEqual(txns[0]["txn_type"], "BUY")  # the most recent one
        ids = [t["txn_id"] for t in txns]
        self.assertEqual(ids, sorted(ids, reverse=True))

    def test_trade_transactions_are_linked_to_their_position(self):
        buy = get_all_transactions(txn_type="BUY")[0]

        self.assertEqual(buy["account_id"], self.main_id)
        self.assertEqual(buy["position_id"], self.position_id)
        self.assertEqual(buy["amount"], Decimal("-200.00"))

    def test_deposits_have_no_position(self):
        deposit_txn = get_all_transactions(account_id=self.other_id)[0]

        self.assertIsNone(deposit_txn["position_id"])
        self.assertEqual(deposit_txn["amount"], Decimal("50.00"))

    def test_filter_by_account(self):
        self.assertEqual(len(get_all_transactions(account_id=self.main_id)), 3)
        self.assertEqual(len(get_all_transactions(account_id=self.other_id)), 1)

    def test_filter_by_type(self):
        self.assertEqual(len(get_all_transactions(txn_type="deposit")), 3)
        self.assertEqual(len(get_all_transactions(txn_type="BUY")), 1)

    def test_filters_can_be_combined(self):
        self.assertEqual(len(get_all_transactions(account_id=self.main_id, txn_type="DEPOSIT")), 2)

    def test_no_matches_returns_an_empty_list(self):
        self.assertEqual(get_all_transactions(txn_type="WITHDRAW"), [])

    def test_bad_type_raises_value_error(self):
        with self.assertRaises(ValueError):
            get_all_transactions(txn_type="REFUND")
