"""
buy_stock(account_id, stock_id, quantity, price, stock_name=None, entry_time=None)

Buys shares and opens a new BUY (long) position. You make money if the
price goes UP before you square off.

    result = buy_stock(1, "NASDAQ:AMZN", 3, 150.10, stock_name="Amazon")
    result["position"]   # the new OPEN position (dict)
    result["account"]    # the account with its new cash balance (dict)

In one go (all or nothing) it:
  1. adds the stock to the Stock table if it's new,
  2. checks there's enough cash and takes quantity x price out,
  3. saves an OPEN position with side "BUY",
  4. saves a BUY cash transaction with a NEGATIVE amount.

- quantity: whole number above 0.
- price: above 0, max 2 decimals (round yfinance prices first: round(p, 2)).
- entry_time: optional datetime, defaults to now.

Raises ValueError (and saves nothing, not even the stock) for bad input, an
unknown account, or not enough cash.
"""

from decimal import Decimal

from django.db.models import Sum
from django.test import TestCase

from polls.models import Account, CTransaction, Position, Stock
from polls.services import buy_stock, create_account, get_or_create_stock


class BuyStockTest(TestCase):

    def setUp(self):
        self.account_id = create_account("Main", "USD", initial_deposit=1000)["account_id"]

    def balance(self):
        return Account.objects.get(account_id=self.account_id).cash_balance

    def test_opens_an_open_buy_position(self):
        result = buy_stock(self.account_id, "NASDAQ:AMZN", 3, "150.10")

        position = result["position"]
        self.assertEqual(position["stock_id"], "NASDAQ:AMZN")
        self.assertEqual(position["account_id"], self.account_id)
        self.assertEqual(position["side"], "BUY")
        self.assertEqual(position["quantity"], 3)
        self.assertEqual(position["entry_price"], Decimal("150.10"))
        self.assertEqual(position["status"], "OPEN")
        self.assertIsNotNone(position["entry_time"])
        self.assertIsNone(position["square_off_price"])
        self.assertIsNone(position["square_off_time"])

    def test_takes_the_cost_out_of_the_cash_balance(self):
        result = buy_stock(self.account_id, "NASDAQ:AMZN", 3, "150.10")

        # 3 x 150.10 = 450.30, and 1000 - 450.30 = 549.70
        self.assertEqual(result["account"]["cash_balance"], Decimal("549.70"))
        self.assertEqual(self.balance(), Decimal("549.70"))

    def test_saves_a_buy_transaction_with_a_negative_amount(self):
        position_id = buy_stock(self.account_id, "NASDAQ:AMZN", 3, "150.10")["position"]["position_id"]

        txn = CTransaction.objects.get(txn_type="BUY")
        self.assertEqual(txn.amount, Decimal("-450.30"))
        self.assertEqual(txn.position_id_id, position_id)

    def test_adds_a_new_stock_to_the_stock_table(self):
        buy_stock(self.account_id, "nasdaq:amzn", 1, 100, stock_name="Amazon")

        stock = Stock.objects.get(stock_id="NASDAQ:AMZN")
        self.assertEqual(stock.exchange, "NASDAQ")
        self.assertEqual(stock.ticker, "AMZN")
        self.assertEqual(stock.stock_name, "Amazon")

    def test_buying_a_stock_already_in_the_table_does_not_duplicate_it(self):
        get_or_create_stock("NASDAQ:AMZN", "Amazon")

        buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)
        buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)

        self.assertEqual(Stock.objects.count(), 1)
        self.assertEqual(Position.objects.count(), 2)  # each buy is its own position

    def test_you_can_spend_the_whole_balance(self):
        result = buy_stock(self.account_id, "NASDAQ:AMZN", 10, 100)
        self.assertEqual(result["account"]["cash_balance"], Decimal("0.00"))

    def test_balance_always_equals_the_sum_of_cash_transactions(self):
        result = buy_stock(self.account_id, "NYSE:IBM", 4, "99.99")

        total = CTransaction.objects.filter(account_id=self.account_id).aggregate(s=Sum("amount"))["s"]
        self.assertEqual(total, result["account"]["cash_balance"])

    def test_not_enough_cash_raises_value_error_and_saves_nothing(self):
        with self.assertRaisesRegex(ValueError, "insufficient funds"):
            buy_stock(self.account_id, "NASDAQ:AMZN", 10, "100.01")  # costs 1000.10

        self.assertEqual(Stock.objects.count(), 0)  # even the new stock is rolled back
        self.assertEqual(Position.objects.count(), 0)
        self.assertEqual(CTransaction.objects.filter(txn_type="BUY").count(), 0)
        self.assertEqual(self.balance(), Decimal("1000.00"))

    def test_unknown_account_raises_value_error_and_saves_nothing(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            buy_stock(999999, "NASDAQ:AMZN", 1, 10)

        self.assertEqual(Stock.objects.count(), 0)
        self.assertEqual(Position.objects.count(), 0)

    def test_price_with_more_than_2_decimals_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "2 decimal places"):
            buy_stock(self.account_id, "NASDAQ:AMZN", 2, 229.1199951171875)
        self.assertEqual(Position.objects.count(), 0)

    def test_bad_input_raises_value_error_and_saves_nothing(self):
        bad_inputs = [
            dict(stock_id="AMZN", quantity=1, price=10),            # not EXCHANGE:TICKER
            dict(stock_id="NASDAQ:AMZN", quantity=0, price=10),     # zero shares
            dict(stock_id="NASDAQ:AMZN", quantity=-1, price=10),    # negative shares
            dict(stock_id="NASDAQ:AMZN", quantity=1.5, price=10),   # half a share
            dict(stock_id="NASDAQ:AMZN", quantity="abc", price=10), # not a number
            dict(stock_id="NASDAQ:AMZN", quantity=True, price=10),  # not a number
            dict(stock_id="NASDAQ:AMZN", quantity=1, price=0),      # free stock
            dict(stock_id="NASDAQ:AMZN", quantity=1, price="0.004"),
            dict(stock_id="NASDAQ:AMZN", quantity=1, price=-10),
            dict(stock_id="NASDAQ:AMZN", quantity=1, price="NaN"),
            dict(stock_id="NASDAQ:AMZN", quantity=1, price=None),
        ]
        for kwargs in bad_inputs:
            with self.subTest(**kwargs):
                with self.assertRaises(ValueError):
                    buy_stock(self.account_id, **kwargs)

        with self.assertRaises(ValueError):  # entry_time must be a datetime, not a string
            buy_stock(self.account_id, "NASDAQ:AMZN", 1, 10, entry_time="2026-01-01")

        self.assertEqual(Stock.objects.count(), 0)
        self.assertEqual(Position.objects.count(), 0)
        self.assertEqual(self.balance(), Decimal("1000.00"))
