"""
square_off_position(position_id, price, square_off_time=None, quantity=None)

Closes all or part of an OPEN position at the current price.

    result = square_off_position(5, 130.50)              # close all of it
    result = square_off_position(5, 130.50, quantity=4)  # close 4 shares only
    result["position"]            # CLOSED position for the shares just closed
    result["remaining_position"]  # still-OPEN position (partial close), else None
    result["account"]             # account with its new cash balance
    result["realized_pnl"]        # profit (+) or loss (-) on the closed shares

What happens to the cash:
  - BUY position:  shares are sold, cash goes UP   (SELL transaction, + amount)
  - SELL position: shares bought back, cash goes DOWN (BUY transaction, - amount)

Profit / loss:
  - BUY:  (square-off price - entry price) x quantity
  - SELL: (entry price - square-off price) x quantity

Partial close (quantity less than the position has): the closed shares are
split into a NEW CLOSED position; the original keeps the rest and stays OPEN.

Raises ValueError (and changes nothing) if the position doesn't exist or is
already closed, quantity is too big, the price/time is bad, or a SELL
position needs more cash to buy back than the account has.
"""

from datetime import timedelta
from decimal import Decimal

from django.db.models import Sum
from django.test import TestCase
from django.utils import timezone

from polls.models import Account, CTransaction, Position
from polls.services import (
    buy_stock,
    create_account,
    get_all_positions,
    sell_stock,
    square_off_position,
    withdraw,
)


class SquareOffSetup(TestCase):
    """Every test starts with one account holding 2000.00 cash."""

    def setUp(self):
        self.account_id = create_account("Main", "USD", initial_deposit=2000)["account_id"]

    def balance(self):
        return Account.objects.get(account_id=self.account_id).cash_balance

    def buy(self, quantity, price, **kwargs):
        return buy_stock(self.account_id, "NASDAQ:AMZN", quantity, price, **kwargs)["position"]["position_id"]

    def short(self, quantity, price):
        return sell_stock(self.account_id, "NASDAQ:AMZN", quantity, price)["position"]["position_id"]

    def last_txn(self, position_id):
        return CTransaction.objects.filter(position_id=position_id).order_by("-txn_id").first()


class SquareOffBuyPositionTest(SquareOffSetup):

    def test_closes_the_position_at_the_given_price(self):
        position_id = self.buy(2, 100)

        result = square_off_position(position_id, "130.50")

        closed = result["position"]
        self.assertEqual(closed["position_id"], position_id)
        self.assertEqual(closed["status"], "CLOSED")
        self.assertEqual(closed["square_off_price"], Decimal("130.50"))
        self.assertIsNotNone(closed["square_off_time"])
        self.assertIsNone(result["remaining_position"])

    def test_profit_when_the_price_went_up(self):
        position_id = self.buy(2, 100)   # cash: 2000 - 200 = 1800

        result = square_off_position(position_id, "130.50")

        self.assertEqual(result["realized_pnl"], Decimal("61.00"))  # (130.50 - 100) x 2
        self.assertEqual(result["account"]["cash_balance"], Decimal("2061.00"))  # 1800 + 261

    def test_selling_the_shares_saves_a_positive_sell_transaction(self):
        position_id = self.buy(2, 100)
        square_off_position(position_id, "130.50")

        txn = self.last_txn(position_id)
        self.assertEqual(txn.txn_type, "SELL")
        self.assertEqual(txn.amount, Decimal("261.00"))

    def test_loss_when_the_price_went_down(self):
        position_id = self.buy(2, 100)

        result = square_off_position(position_id, 90)

        self.assertEqual(result["realized_pnl"], Decimal("-20"))  # (90 - 100) x 2
        self.assertEqual(result["account"]["cash_balance"], Decimal("1980.00"))


class SquareOffSellPositionTest(SquareOffSetup):

    def test_profit_when_the_price_went_down(self):
        position_id = self.short(2, 100)  # cash: 2000 + 200 = 2200

        result = square_off_position(position_id, 80)

        self.assertEqual(result["position"]["status"], "CLOSED")
        self.assertEqual(result["realized_pnl"], Decimal("40"))  # (100 - 80) x 2
        self.assertEqual(result["account"]["cash_balance"], Decimal("2040.00"))  # 2200 - 160

    def test_buying_the_shares_back_saves_a_negative_buy_transaction(self):
        position_id = self.short(2, 100)
        square_off_position(position_id, 80)

        txn = self.last_txn(position_id)
        self.assertEqual(txn.txn_type, "BUY")
        self.assertEqual(txn.amount, Decimal("-160"))

    def test_loss_when_the_price_went_up(self):
        position_id = self.short(2, 100)

        result = square_off_position(position_id, 125)

        self.assertEqual(result["realized_pnl"], Decimal("-50"))  # (100 - 125) x 2
        self.assertEqual(result["account"]["cash_balance"], Decimal("1950.00"))

    def test_not_enough_cash_to_buy_back_raises_value_error_and_keeps_it_open(self):
        position_id = self.short(10, 100)   # cash: 3000
        withdraw(self.account_id, 2900)     # cash: 100

        with self.assertRaisesRegex(ValueError, "insufficient funds"):
            square_off_position(position_id, 50)  # buying back costs 500

        position = Position.objects.get(position_id=position_id)
        self.assertEqual(position.status, "OPEN")
        self.assertIsNone(position.square_off_price)
        self.assertEqual(CTransaction.objects.filter(position_id=position_id).count(), 1)
        self.assertEqual(self.balance(), Decimal("100.00"))


class PartialSquareOffTest(SquareOffSetup):

    def test_closing_some_shares_splits_the_position_in_two(self):
        entry = timezone.now()
        position_id = self.buy(10, 100, entry_time=entry)

        result = square_off_position(position_id, 120, quantity=4)

        # the 4 closed shares become a NEW CLOSED position...
        closed = result["position"]
        self.assertNotEqual(closed["position_id"], position_id)
        self.assertEqual(closed["status"], "CLOSED")
        self.assertEqual(closed["quantity"], 4)
        self.assertEqual(closed["square_off_price"], Decimal("120.00"))
        # ...with the same stock, account, side and entry as the original
        self.assertEqual(closed["stock_id"], "NASDAQ:AMZN")
        self.assertEqual(closed["account_id"], self.account_id)
        self.assertEqual(closed["side"], "BUY")
        self.assertEqual(closed["entry_price"], Decimal("100.00"))
        self.assertEqual(closed["entry_time"], entry)

        # the original keeps the other 6 shares and stays OPEN
        remaining = result["remaining_position"]
        self.assertEqual(remaining["position_id"], position_id)
        self.assertEqual(remaining["status"], "OPEN")
        self.assertEqual(remaining["quantity"], 6)
        self.assertIsNone(remaining["square_off_price"])

    def test_cash_and_profit_only_count_the_closed_shares(self):
        position_id = self.buy(10, 100)  # cash: 1000

        result = square_off_position(position_id, 120, quantity=4)

        self.assertEqual(result["realized_pnl"], Decimal("80"))  # (120 - 100) x 4
        self.assertEqual(result["account"]["cash_balance"], Decimal("1480.00"))  # 1000 + 480
        txn = CTransaction.objects.get(position_id=result["position"]["position_id"])
        self.assertEqual(txn.txn_type, "SELL")
        self.assertEqual(txn.amount, Decimal("480"))

    def test_partial_close_of_a_sell_position(self):
        position_id = self.short(10, 100)  # cash: 3000

        result = square_off_position(position_id, 90, quantity=3)

        self.assertEqual(result["position"]["side"], "SELL")
        self.assertEqual(result["position"]["quantity"], 3)
        self.assertEqual(result["remaining_position"]["quantity"], 7)
        self.assertEqual(result["realized_pnl"], Decimal("30"))  # (100 - 90) x 3
        self.assertEqual(result["account"]["cash_balance"], Decimal("2730.00"))  # 3000 - 270

    def test_close_in_pieces_until_nothing_is_left(self):
        position_id = self.buy(10, 100)  # cash: 1000
        square_off_position(position_id, 110, quantity=5)  # +550
        square_off_position(position_id, 120, quantity=3)  # +360

        last = square_off_position(position_id, 130)  # no quantity = the remaining 2, +260

        self.assertEqual(last["position"]["position_id"], position_id)
        self.assertEqual(last["position"]["quantity"], 2)
        self.assertEqual(last["position"]["status"], "CLOSED")
        self.assertIsNone(last["remaining_position"])
        self.assertEqual(sorted(p["quantity"] for p in get_all_positions(status="CLOSED")), [2, 3, 5])
        self.assertEqual(get_all_positions(status="OPEN"), [])
        self.assertEqual(self.balance(), Decimal("2170.00"))

    def test_quantity_equal_to_the_whole_position_is_a_full_close(self):
        position_id = self.buy(10, 100)

        result = square_off_position(position_id, 110, quantity=10)

        self.assertEqual(result["position"]["position_id"], position_id)
        self.assertIsNone(result["remaining_position"])
        self.assertEqual(Position.objects.count(), 1)  # no split

    def test_not_enough_cash_on_a_partial_short_close_changes_nothing(self):
        position_id = self.short(10, 100)  # cash: 3000
        withdraw(self.account_id, 2900)    # cash: 100

        with self.assertRaisesRegex(ValueError, "insufficient funds"):
            square_off_position(position_id, 50, quantity=3)  # needs 150

        position = Position.objects.get(position_id=position_id)
        self.assertEqual((position.status, position.quantity), ("OPEN", 10))
        self.assertEqual(Position.objects.count(), 1)
        self.assertEqual(self.balance(), Decimal("100.00"))

    def test_more_shares_than_the_position_has_raises_value_error(self):
        position_id = self.buy(10, 100)

        with self.assertRaisesRegex(ValueError, "only has 10"):
            square_off_position(position_id, 110, quantity=11)

        position = Position.objects.get(position_id=position_id)
        self.assertEqual((position.status, position.quantity), ("OPEN", 10))
        self.assertEqual(Position.objects.count(), 1)

    def test_bad_quantities_raise_value_error(self):
        position_id = self.buy(10, 100)

        for quantity in [0, -1, 2.5, "abc", True]:
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValueError):
                    square_off_position(position_id, 110, quantity=quantity)

        self.assertEqual(Position.objects.get(position_id=position_id).quantity, 10)
        self.assertEqual(Position.objects.count(), 1)


class SquareOffRulesTest(SquareOffSetup):

    def test_balance_always_equals_the_sum_of_cash_transactions(self):
        long_id = self.buy(7, "99.99")
        short_id = sell_stock(self.account_id, "NYSE:IBM", 5, "20.50")["position"]["position_id"]
        square_off_position(long_id, "101.01", quantity=2)
        square_off_position(short_id, "19.75", quantity=4)
        square_off_position(long_id, "98.50")

        total = CTransaction.objects.filter(account_id=self.account_id).aggregate(s=Sum("amount"))["s"]
        self.assertEqual(total, self.balance())

    def test_a_position_can_not_be_squared_off_twice(self):
        position_id = self.buy(1, 100)
        square_off_position(position_id, 110)
        balance = self.balance()

        with self.assertRaisesRegex(ValueError, "already closed"):
            square_off_position(position_id, 120)
        with self.assertRaisesRegex(ValueError, "already closed"):
            square_off_position(position_id, 120, quantity=1)

        self.assertEqual(self.balance(), balance)
        self.assertEqual(CTransaction.objects.filter(position_id=position_id).count(), 2)

    def test_unknown_position_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            square_off_position(999999, 100)

    def test_square_off_time_before_the_entry_time_raises_value_error(self):
        entry = timezone.now()
        position_id = self.buy(1, 100, entry_time=entry)

        with self.assertRaisesRegex(ValueError, "before"):
            square_off_position(position_id, 110, square_off_time=entry - timedelta(seconds=1))

        self.assertEqual(Position.objects.get(position_id=position_id).status, "OPEN")

    def test_bad_price_or_time_raises_value_error_and_keeps_it_open(self):
        position_id = self.buy(1, 100)

        for price in [0, -1, "abc", "1.001", None]:
            with self.subTest(price=price):
                with self.assertRaises(ValueError):
                    square_off_position(position_id, price)
        with self.assertRaises(ValueError):  # time must be a datetime, not a string
            square_off_position(position_id, 100, square_off_time="2026-01-01")

        self.assertEqual(Position.objects.get(position_id=position_id).status, "OPEN")
