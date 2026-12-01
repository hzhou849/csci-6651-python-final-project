"""
get_all_transactions(account_id=None, txn_type=None, ticker_id=None)

Returns cash transactions as a list of dicts, newest first. This is the full
history: every deposit, withdrawal, buy and sell. All filters are optional
and can be combined.

    get_all_transactions()                                  # everything
    get_all_transactions(account_id=1)                      # one account's history
    get_all_transactions(txn_type="SELL")                   # one type (case doesn't matter)
    get_all_transactions(ticker_id="AMZN")                  # every AMZN buy / sell
    get_all_transactions(account_id=1, ticker_id="AMZN", txn_type="buy")

Each dict: {"txn_id", "account_id", "txn_type", "amount", "txn_time",
            "ticker_id", "quantity", "price", "realized_pnl"}
  - amount: + money in, - money out
  - ticker_id / quantity / price: only for BUY / SELL
  - realized_pnl: only for SELL

Raises ValueError if txn_type isn't DEPOSIT, WITHDRAW, BUY or SELL, or
ticker_id isn't a valid ticker.
"""

from decimal import Decimal

from django.test import TestCase

from polls.services import (
    buy_stock,
    create_account,
    deposit,
    get_all_transactions,
    sell_stock,
)


class GetAllTransactionsTest(TestCase):
    """
    Every test starts with, oldest to newest:
      - Main account:  DEPOSIT +1000, DEPOSIT +25, BUY 2 AMZN @ 100 (-200),
                       BUY 1 IBM @ 50 (-50), SELL 1 AMZN @ 120 (+120, P&L +20)
      - Other account: DEPOSIT +50
    """

    def setUp(self):
        self.main_id = create_account("Main", initial_deposit=1000)["account_id"]
        self.other_id = create_account("Other", initial_deposit=50)["account_id"]
        deposit(self.main_id, 25)
        buy_stock(self.main_id, "AMZN", 2, 100)
        buy_stock(self.main_id, "IBM", 1, 50)
        sell_stock(self.main_id, "AMZN", 1, 120)

    def test_returns_every_transaction_newest_first(self):
        txns = get_all_transactions()

        self.assertEqual(len(txns), 6)
        self.assertEqual(txns[0]["txn_type"], "SELL")  # the most recent one
        ids = [t["txn_id"] for t in txns]
        self.assertEqual(ids, sorted(ids, reverse=True))

    def test_buys_and_sells_show_the_trade_details(self):
        buy = get_all_transactions(txn_type="BUY", ticker_id="AMZN")[0]
        sell = get_all_transactions(txn_type="SELL")[0]

        self.assertEqual((buy["ticker_id"], buy["quantity"], buy["price"]), ("AMZN", 2, Decimal("100.00")))
        self.assertEqual(buy["amount"], Decimal("-200.00"))
        self.assertIsNone(buy["realized_pnl"])
        self.assertEqual((sell["ticker_id"], sell["quantity"], sell["price"]), ("AMZN", 1, Decimal("120.00")))
        self.assertEqual(sell["amount"], Decimal("120.00"))
        self.assertEqual(sell["realized_pnl"], Decimal("20.00"))

    def test_deposits_have_no_trade_details(self):
        txn = get_all_transactions(account_id=self.other_id)[0]

        self.assertEqual(txn["amount"], Decimal("50.00"))
        self.assertIsNone(txn["ticker_id"])
        self.assertIsNone(txn["quantity"])
        self.assertIsNone(txn["price"])

    def test_filter_by_account(self):
        self.assertEqual(len(get_all_transactions(account_id=self.main_id)), 5)
        self.assertEqual(len(get_all_transactions(account_id=self.other_id)), 1)

    def test_filter_by_type(self):
        self.assertEqual(len(get_all_transactions(txn_type="deposit")), 3)
        self.assertEqual(len(get_all_transactions(txn_type="BUY")), 2)

    def test_filter_by_ticker(self):
        amzn = get_all_transactions(ticker_id="amzn")
        self.assertEqual([t["txn_type"] for t in amzn], ["SELL", "BUY"])

    def test_filters_can_be_combined(self):
        self.assertEqual(len(get_all_transactions(account_id=self.main_id, txn_type="DEPOSIT")), 2)
        self.assertEqual(len(get_all_transactions(ticker_id="AMZN", txn_type="BUY")), 1)

    def test_no_matches_returns_an_empty_list(self):
        self.assertEqual(get_all_transactions(txn_type="WITHDRAW"), [])
        self.assertEqual(get_all_transactions(ticker_id="GE"), [])

    def test_bad_type_raises_value_error(self):
        with self.assertRaises(ValueError):
            get_all_transactions(txn_type="REFUND")

    def test_bad_ticker_raises_value_error(self):
        with self.assertRaises(ValueError):
            get_all_transactions(ticker_id="NASDAQ:AMZN")
