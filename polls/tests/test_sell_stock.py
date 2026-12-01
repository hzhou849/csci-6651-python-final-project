"""
sell_stock(account_id, ticker_id, quantity, price, trade_time=None)

Sells shares of a stock the account holds.

    buy_stock(1, "AMZN", 10, 100)
    buy_stock(1, "AMZN", 5, 130)          # holds 15 AMZN @ 110 average

    result = sell_stock(1, "AMZN", 6, 120)
    result["position"]       # what's left: 9 AMZN, still @ 110 average
                             # (None if every share was sold)
    result["account"]        # the account with its new cash balance
    result["realized_pnl"]   # profit (+) or loss (-) on the 6 shares sold

The shares sold are valued at the average price, so:

    realized_pnl = 6 x 120 - 6 x 110 = 720 - 660 = +60

- You can only sell shares you hold (no short selling).
- Selling every share deletes the position.
- Selling some keeps the same average price on the shares left.
- Saves a SELL cash transaction (ticker, quantity, price, POSITIVE amount,
  realized_pnl).

Raises ValueError (and changes nothing) for bad input, an unknown account,
a stock the account doesn't hold, or more shares than it holds.
"""

from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from django.db.models import Sum
from django.test import TestCase

from polls.models import Account, CTransaction, Position
from polls.services import buy_stock, create_account, get_position, sell_stock

UTC = dt_timezone.utc


class SellStockTest(TestCase):
    """Every test starts with 1000.00 cash and 15 AMZN at a 110 average (10 @ 100 + 5 @ 130)."""

    def setUp(self):
        self.account_id = create_account("Main", initial_deposit=2650)["account_id"]
        buy_stock(self.account_id, "AMZN", 10, 100)
        buy_stock(self.account_id, "AMZN", 5, 130)  # cash left: 2650 - 1650 = 1000

    def balance(self):
        return Account.objects.get(account_id=self.account_id).cash_balance

    def test_selling_some_shares_keeps_the_rest_at_the_same_average(self):
        result = sell_stock(self.account_id, "AMZN", 6, 120)

        position = result["position"]
        self.assertEqual(position["quantity"], 9)                     # 15 - 6
        self.assertEqual(position["average_price"], Decimal("110.0000"))
        self.assertEqual(position["total_cost"], Decimal("990.00"))   # 1650 - 6 x 110

    def test_profit_is_based_on_the_average_price(self):
        result = sell_stock(self.account_id, "AMZN", 6, 120)

        self.assertEqual(result["realized_pnl"], Decimal("60.00"))  # 6 x (120 - 110)

    def test_loss_when_selling_below_the_average_price(self):
        result = sell_stock(self.account_id, "AMZN", 5, 100)

        self.assertEqual(result["realized_pnl"], Decimal("-50.00"))  # 5 x (100 - 110)

    def test_adds_the_sale_money_to_the_cash_balance(self):
        result = sell_stock(self.account_id, "AMZN", 6, 120)

        # 6 x 120 = 720, and 1000 + 720 = 1720
        self.assertEqual(result["account"]["cash_balance"], Decimal("1720.00"))
        self.assertEqual(self.balance(), Decimal("1720.00"))

    def test_saves_a_sell_transaction_with_the_trade_details(self):
        sell_stock(self.account_id, "AMZN", 6, 120)

        txn = CTransaction.objects.get(txn_type="SELL")
        self.assertEqual(txn.account_id, self.account_id)
        self.assertEqual(txn.ticker_id, "AMZN")
        self.assertEqual(txn.quantity, 6)
        self.assertEqual(txn.price, Decimal("120.00"))
        self.assertEqual(txn.amount, Decimal("720.00"))      # money in is positive
        self.assertEqual(txn.realized_pnl, Decimal("60.00"))

    def test_selling_every_share_deletes_the_position(self):
        result = sell_stock(self.account_id, "AMZN", 15, 120)

        self.assertIsNone(result["position"])
        self.assertIsNone(get_position(self.account_id, "AMZN"))
        self.assertEqual(result["realized_pnl"], Decimal("150.00"))  # 1800 - 1650

    def test_buying_again_after_selling_everything_starts_a_fresh_average(self):
        sell_stock(self.account_id, "AMZN", 15, 120)

        position = buy_stock(self.account_id, "AMZN", 2, 200)["position"]

        self.assertEqual(position["quantity"], 2)
        self.assertEqual(position["average_price"], Decimal("200.0000"))

    def test_selling_in_pieces_adds_up_to_selling_all_at_once(self):
        # holds 15 for 1650 in total; selling them all at 120 brings in 1800
        pnl = [
            sell_stock(self.account_id, "AMZN", 4, 120)["realized_pnl"],
            sell_stock(self.account_id, "AMZN", 7, 120)["realized_pnl"],
            sell_stock(self.account_id, "AMZN", 4, 120)["realized_pnl"],
        ]
        self.assertEqual(sum(pnl), Decimal("150.00"))  # 1800 - 1650
        self.assertIsNone(get_position(self.account_id, "AMZN"))

    def test_cents_from_averaging_are_never_lost(self):
        # 3 shares for 30.02 in total: average 10.00666...
        account_id = create_account("Cents", initial_deposit=100)["account_id"]
        buy_stock(account_id, "IBM", 1, 10.00)
        buy_stock(account_id, "IBM", 2, 10.01)

        first = sell_stock(account_id, "IBM", 1, 11)   # cost of 1 share rounds to 10.01
        second = sell_stock(account_id, "IBM", 2, 11)  # the last 2 carry the other 20.01

        self.assertEqual(first["realized_pnl"], Decimal("0.99"))
        self.assertEqual(second["realized_pnl"], Decimal("1.99"))
        self.assertEqual(first["realized_pnl"] + second["realized_pnl"], Decimal("2.98"))  # 33 - 30.02

    def test_updated_at_moves_but_opened_at_stays(self):
        opened_at = Position.objects.get(account_id=self.account_id, ticker_id="AMZN").opened_at
        sold_at = datetime(2099, 1, 1, tzinfo=UTC)

        position = sell_stock(self.account_id, "AMZN", 1, 120, trade_time=sold_at)["position"]

        self.assertEqual(position["opened_at"], opened_at)
        self.assertEqual(position["updated_at"], sold_at)

    def test_balance_always_equals_the_sum_of_cash_transactions(self):
        sell_stock(self.account_id, "AMZN", 7, 121.37)
        result = sell_stock(self.account_id, "AMZN", 8, 98.11)

        total = CTransaction.objects.filter(account_id=self.account_id).aggregate(s=Sum("amount"))["s"]
        self.assertEqual(total, result["account"]["cash_balance"])

    def test_selling_more_than_you_hold_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "only holds 15"):
            sell_stock(self.account_id, "AMZN", 16, 120)

        self.assertEqual(get_position(self.account_id, "AMZN")["quantity"], 15)
        self.assertEqual(self.balance(), Decimal("1000.00"))

    def test_selling_a_stock_you_do_not_hold_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "doesn't hold any IBM"):
            sell_stock(self.account_id, "IBM", 1, 50)

    def test_unknown_account_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            sell_stock(999999, "AMZN", 1, 120)

    def test_bad_input_raises_value_error_and_changes_nothing(self):
        bad_inputs = [
            dict(ticker_id="NASDAQ:AMZN", quantity=1, price=120),
            dict(ticker_id="AMZN", quantity=0, price=120),
            dict(ticker_id="AMZN", quantity=2.5, price=120),
            dict(ticker_id="AMZN", quantity=1, price=0),
            dict(ticker_id="AMZN", quantity=1, price=120.001),
            dict(ticker_id="AMZN", quantity=1, price=None),
        ]
        for kwargs in bad_inputs:
            with self.subTest(**kwargs):
                with self.assertRaises(ValueError):
                    sell_stock(self.account_id, **kwargs)

        with self.assertRaises(ValueError):  # trade_time must be a datetime, not a string
            sell_stock(self.account_id, "AMZN", 1, 120, trade_time="2026-01-01")

        self.assertEqual(get_position(self.account_id, "AMZN")["quantity"], 15)
        self.assertEqual(CTransaction.objects.filter(txn_type="SELL").count(), 0)
        self.assertEqual(self.balance(), Decimal("1000.00"))
