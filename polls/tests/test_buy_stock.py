"""
buy_stock(account_id, ticker_id, quantity, price, stock_name=None, trade_time=None)

Buys shares of a stock. Each account has ONE position per stock: buying a
stock the account already holds adds to that position and averages the price.

    result = buy_stock(1, "AMZN", 10, 100.00)   # holds 10 AMZN @ 100
    result = buy_stock(1, "AMZN", 5, 130.00)    # now 15 AMZN @ 110 (averaged)
    result["position"]   # {"account_id", "ticker_id", "quantity", "average_price",
                         #  "total_cost", "opened_at", "updated_at"}
    result["account"]    # the account with its new cash balance

    average_price = total_cost / quantity
                  = (10 x 100 + 5 x 130) / 15 = 1650 / 15 = 110

In one go (all or nothing) it:
  1. adds the stock to the Stock table if it's new,
  2. checks there's enough cash and takes quantity x price out,
  3. creates the position, or adds to it,
  4. saves a BUY cash transaction (ticker, quantity, price, NEGATIVE amount).

- quantity: whole number above 0.
- price: above 0, max 2 decimals (round yfinance prices first: round(p, 2)).
- trade_time: optional datetime, defaults to now.

Raises ValueError (and saves nothing, not even the stock) for bad input, an
unknown account, or not enough cash.
"""

from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from django.db.models import Sum
from django.test import TestCase

from polls.models import Account, CTransaction, Position, Stock
from polls.services import buy_stock, create_account, get_or_create_stock

UTC = dt_timezone.utc


class BuyStockTest(TestCase):

    def setUp(self):
        self.account_id = create_account("Main", initial_deposit=5000)["account_id"]

    def balance(self):
        return Account.objects.get(account_id=self.account_id).cash_balance

    def test_first_buy_opens_a_position(self):
        result = buy_stock(self.account_id, "AMZN", 3, 150.10)

        position = result["position"]
        self.assertEqual(position["account_id"], self.account_id)
        self.assertEqual(position["ticker_id"], "AMZN")
        self.assertEqual(position["quantity"], 3)
        self.assertEqual(position["average_price"], Decimal("150.1000"))
        self.assertEqual(position["total_cost"], Decimal("450.30"))
        self.assertIsNotNone(position["opened_at"])
        self.assertEqual(Position.objects.count(), 1)

    def test_takes_the_cost_out_of_the_cash_balance(self):
        result = buy_stock(self.account_id, "AMZN", 3, 150.10)

        # 3 x 150.10 = 450.30, and 5000 - 450.30 = 4549.70
        self.assertEqual(result["account"]["cash_balance"], Decimal("4549.70"))
        self.assertEqual(self.balance(), Decimal("4549.70"))

    def test_buying_the_same_stock_again_averages_the_price(self):
        buy_stock(self.account_id, "AMZN", 10, 100)

        result = buy_stock(self.account_id, "AMZN", 5, 130)

        position = result["position"]
        self.assertEqual(position["quantity"], 15)                    # 10 + 5
        self.assertEqual(position["total_cost"], Decimal("1650.00"))  # 1000 + 650
        self.assertEqual(position["average_price"], Decimal("110.0000"))  # 1650 / 15
        self.assertEqual(Position.objects.count(), 1)                 # still ONE row

    def test_average_price_is_shown_with_4_decimals(self):
        buy_stock(self.account_id, "AMZN", 1, 10.00)
        result = buy_stock(self.account_id, "AMZN", 2, 10.01)

        # total_cost is exact (30.02); the average 10.00666... is rounded for display
        self.assertEqual(result["position"]["total_cost"], Decimal("30.02"))
        self.assertEqual(result["position"]["average_price"], Decimal("10.0067"))

    def test_opened_at_stays_and_updated_at_moves_on_each_buy(self):
        first = datetime(2026, 1, 5, tzinfo=UTC)
        second = datetime(2026, 2, 10, tzinfo=UTC)
        buy_stock(self.account_id, "AMZN", 1, 100, trade_time=first)

        position = buy_stock(self.account_id, "AMZN", 1, 100, trade_time=second)["position"]

        self.assertEqual(position["opened_at"], first)
        self.assertEqual(position["updated_at"], second)

    def test_different_stocks_get_their_own_positions(self):
        buy_stock(self.account_id, "AMZN", 1, 100)
        buy_stock(self.account_id, "IBM", 1, 50)
        self.assertEqual(Position.objects.count(), 2)

    def test_different_accounts_get_their_own_positions(self):
        other_id = create_account("Other", initial_deposit=1000)["account_id"]
        buy_stock(self.account_id, "AMZN", 1, 100)
        buy_stock(other_id, "AMZN", 2, 120)

        mine = Position.objects.get(account_id=self.account_id, ticker_id="AMZN")
        theirs = Position.objects.get(account_id=other_id, ticker_id="AMZN")
        self.assertEqual((mine.quantity, mine.total_cost), (1, Decimal("100.00")))
        self.assertEqual((theirs.quantity, theirs.total_cost), (2, Decimal("240.00")))

    def test_saves_a_buy_transaction_with_the_trade_details(self):
        buy_stock(self.account_id, "AMZN", 3, 150.10)

        txn = CTransaction.objects.get(txn_type="BUY")
        self.assertEqual(txn.account_id, self.account_id)
        self.assertEqual(txn.ticker_id, "AMZN")
        self.assertEqual(txn.quantity, 3)
        self.assertEqual(txn.price, Decimal("150.10"))
        self.assertEqual(txn.amount, Decimal("-450.30"))  # money out is negative
        self.assertIsNone(txn.realized_pnl)              # only sales have a P&L

    def test_each_buy_is_its_own_transaction(self):
        buy_stock(self.account_id, "AMZN", 10, 100)
        buy_stock(self.account_id, "AMZN", 5, 130)

        buys = CTransaction.objects.filter(txn_type="BUY").order_by("txn_id")
        self.assertEqual([(t.quantity, t.price) for t in buys],
                         [(10, Decimal("100.00")), (5, Decimal("130.00"))])

    def test_adds_a_new_stock_to_the_stock_table(self):
        buy_stock(self.account_id, "amzn", 1, 100, stock_name="Amazon")

        self.assertEqual(Stock.objects.get(ticker_id="AMZN").stock_name, "Amazon")

    def test_buying_a_stock_already_in_the_table_does_not_duplicate_it(self):
        get_or_create_stock("AMZN", "Amazon")
        buy_stock(self.account_id, "AMZN", 1, 100)
        self.assertEqual(Stock.objects.count(), 1)

    def test_you_can_spend_the_whole_balance(self):
        result = buy_stock(self.account_id, "AMZN", 50, 100)
        self.assertEqual(result["account"]["cash_balance"], Decimal("0.00"))

    def test_balance_always_equals_the_sum_of_cash_transactions(self):
        buy_stock(self.account_id, "AMZN", 4, 99.99)
        result = buy_stock(self.account_id, "AMZN", 3, 101.37)

        total = CTransaction.objects.filter(account_id=self.account_id).aggregate(s=Sum("amount"))["s"]
        self.assertEqual(total, result["account"]["cash_balance"])

    def test_not_enough_cash_raises_value_error_and_saves_nothing(self):
        with self.assertRaisesRegex(ValueError, "insufficient funds"):
            buy_stock(self.account_id, "AMZN", 50, 100.01)  # costs 5000.50

        self.assertEqual(Stock.objects.count(), 0)  # even the new stock is rolled back
        self.assertEqual(Position.objects.count(), 0)
        self.assertEqual(CTransaction.objects.filter(txn_type="BUY").count(), 0)
        self.assertEqual(self.balance(), Decimal("5000.00"))

    def test_not_enough_cash_leaves_an_existing_position_unchanged(self):
        buy_stock(self.account_id, "AMZN", 10, 100)  # cash left: 4000

        with self.assertRaisesRegex(ValueError, "insufficient funds"):
            buy_stock(self.account_id, "AMZN", 41, 100)  # needs 4100

        position = Position.objects.get(account_id=self.account_id, ticker_id="AMZN")
        self.assertEqual((position.quantity, position.total_cost), (10, Decimal("1000.00")))

    def test_unknown_account_raises_value_error_and_saves_nothing(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            buy_stock(999999, "AMZN", 1, 10)

        self.assertEqual(Stock.objects.count(), 0)
        self.assertEqual(Position.objects.count(), 0)

    def test_price_with_more_than_2_decimals_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "2 decimal places"):
            buy_stock(self.account_id, "AMZN", 2, 229.1199951171875)
        self.assertEqual(Position.objects.count(), 0)

    def test_float_prices_are_stored_exactly(self):
        result = buy_stock(self.account_id, "AMZN", 3, 150.10)

        self.assertEqual(result["position"]["total_cost"], Decimal("450.30"))
        self.assertEqual(CTransaction.objects.get(txn_type="BUY").price, Decimal("150.10"))

    def test_float_math_noise_must_be_rounded_first(self):
        price = 0.1 + 0.2  # really 0.30000000000000004 because of how floats work

        with self.assertRaisesRegex(ValueError, "2 decimal places"):
            buy_stock(self.account_id, "AMZN", 1, price)

        # round to cents before passing it in, and it works
        result = buy_stock(self.account_id, "AMZN", 1, round(price, 2))
        self.assertEqual(result["position"]["total_cost"], Decimal("0.30"))

    def test_bad_input_raises_value_error_and_saves_nothing(self):
        bad_inputs = [
            dict(ticker_id="NASDAQ:AMZN", quantity=1, price=10),  # just the ticker, please
            dict(ticker_id="", quantity=1, price=10),
            dict(ticker_id="AMZN", quantity=0, price=10),         # zero shares
            dict(ticker_id="AMZN", quantity=-1, price=10),        # negative shares
            dict(ticker_id="AMZN", quantity=1.5, price=10),       # half a share
            dict(ticker_id="AMZN", quantity="abc", price=10),     # not a number
            dict(ticker_id="AMZN", quantity=True, price=10),      # not a number
            dict(ticker_id="AMZN", quantity=1, price=0),          # free stock
            dict(ticker_id="AMZN", quantity=1, price=0.004),
            dict(ticker_id="AMZN", quantity=1, price=-10),
            dict(ticker_id="AMZN", quantity=1, price=float("nan")),
            dict(ticker_id="AMZN", quantity=1, price=None),
        ]
        for kwargs in bad_inputs:
            with self.subTest(**kwargs):
                with self.assertRaises(ValueError):
                    buy_stock(self.account_id, **kwargs)

        with self.assertRaises(ValueError):  # trade_time must be a datetime, not a string
            buy_stock(self.account_id, "AMZN", 1, 10, trade_time="2026-01-01")

        self.assertEqual(Stock.objects.count(), 0)
        self.assertEqual(Position.objects.count(), 0)
        self.assertEqual(self.balance(), Decimal("5000.00"))
