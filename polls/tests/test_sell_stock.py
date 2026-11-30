"""
sell_stock(account_id, stock_id, quantity, price, stock_name=None, entry_time=None)

SHORT sells shares and opens a new SELL (short) position. You make money if
the price goes DOWN before you square off.

    result = sell_stock(1, "NASDAQ:AMZN", 3, 150.10)
    result["position"]   # the new OPEN position, side "SELL"
    result["account"]    # the account with its new cash balance

IMPORTANT: this is NOT how you get out of a stock you bought.
To close any position (BUY or SELL) use square_off_position.

In one go (all or nothing) it:
  1. adds the stock to the Stock table if it's new,
  2. ADDS quantity x price to the cash balance,
  3. saves an OPEN position with side "SELL",
  4. saves a SELL cash transaction with a POSITIVE amount.

Same arguments and rules as buy_stock. Raises ValueError (and saves nothing)
for bad input or an unknown account.
"""

from decimal import Decimal

from django.test import TestCase

from polls.models import CTransaction, Position, Stock
from polls.services import create_account, sell_stock


class SellStockTest(TestCase):

    def setUp(self):
        self.account_id = create_account("Main", "USD", initial_deposit=100)["account_id"]

    def test_opens_an_open_sell_position(self):
        result = sell_stock(self.account_id, "NASDAQ:AMZN", 3, "150.10")

        position = result["position"]
        self.assertEqual(position["side"], "SELL")
        self.assertEqual(position["status"], "OPEN")
        self.assertEqual(position["quantity"], 3)
        self.assertEqual(position["entry_price"], Decimal("150.10"))

    def test_adds_the_sale_money_to_the_cash_balance(self):
        result = sell_stock(self.account_id, "NASDAQ:AMZN", 3, "150.10")

        # 3 x 150.10 = 450.30, and 100 + 450.30 = 550.30
        self.assertEqual(result["account"]["cash_balance"], Decimal("550.30"))

    def test_saves_a_sell_transaction_with_a_positive_amount(self):
        position_id = sell_stock(self.account_id, "NASDAQ:AMZN", 3, "150.10")["position"]["position_id"]

        txn = CTransaction.objects.get(position_id=position_id)
        self.assertEqual(txn.txn_type, "SELL")
        self.assertEqual(txn.amount, Decimal("450.30"))

    def test_adds_a_new_stock_to_the_stock_table(self):
        sell_stock(self.account_id, "nasdaq:amzn", 1, 10, stock_name="Amazon")
        self.assertEqual(Stock.objects.get(stock_id="NASDAQ:AMZN").stock_name, "Amazon")

    def test_unknown_account_raises_value_error_and_saves_nothing(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            sell_stock(999999, "NASDAQ:AMZN", 1, 10)

        self.assertEqual(Stock.objects.count(), 0)
        self.assertEqual(Position.objects.count(), 0)

    def test_bad_input_raises_value_error_and_saves_nothing(self):
        bad_inputs = [
            dict(stock_id="AMZN", quantity=1, price=10),
            dict(stock_id="NASDAQ:AMZN", quantity=0, price=10),
            dict(stock_id="NASDAQ:AMZN", quantity=1, price=0),
            dict(stock_id="NASDAQ:AMZN", quantity=1, price="10.001"),
        ]
        for kwargs in bad_inputs:
            with self.subTest(**kwargs):
                with self.assertRaises(ValueError):
                    sell_stock(self.account_id, **kwargs)

        self.assertEqual(Position.objects.count(), 0)
