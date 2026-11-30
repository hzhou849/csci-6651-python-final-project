"""
get_realized_pnl(account_id, since=None, until=None)

Returns the total profit (+) or loss (-) from the account's CLOSED positions,
as a Decimal with 2 decimals. OPEN positions are not counted.

    get_realized_pnl(1)                                # all time
    get_realized_pnl(1, since=start)                   # squared off on/after start
    get_realized_pnl(1, since=start, until=end)        # between two datetimes (both included)

Each closed position counts as:
  - BUY:  (square-off price - entry price) x quantity
  - SELL: (entry price - square-off price) x quantity

The dates filter on square_off_time (when the profit/loss was made).

Raises ValueError if the account doesn't exist or since/until aren't datetimes.
"""

from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

from django.test import TestCase

from polls.services import (
    buy_stock,
    create_account,
    get_realized_pnl,
    sell_stock,
    square_off_position,
)

UTC = dt_timezone.utc


class GetRealizedPnlTest(TestCase):

    def setUp(self):
        self.account_id = create_account("Main", "USD", initial_deposit=5000)["account_id"]
        self.other_id = create_account("Other", "USD", initial_deposit=5000)["account_id"]

    def test_zero_when_nothing_has_been_closed(self):
        self.assertEqual(get_realized_pnl(self.account_id), Decimal("0.00"))

    def test_open_positions_are_not_counted(self):
        buy_stock(self.account_id, "NASDAQ:AMZN", 5, 100)  # still OPEN
        self.assertEqual(get_realized_pnl(self.account_id), Decimal("0.00"))

    def test_adds_up_profits_and_losses_on_both_sides(self):
        long_win = buy_stock(self.account_id, "NASDAQ:AMZN", 2, 100)["position"]["position_id"]
        long_loss = buy_stock(self.account_id, "NASDAQ:AMZN", 3, "50.50")["position"]["position_id"]
        short_win = sell_stock(self.account_id, "NYSE:IBM", 4, 20)["position"]["position_id"]
        short_loss = sell_stock(self.account_id, "NYSE:IBM", 1, 10)["position"]["position_id"]

        square_off_position(long_win, "130.25")   # (130.25 - 100)  x 2 = +60.50
        square_off_position(long_loss, "40.00")   # (40 - 50.50)    x 3 = -31.50
        square_off_position(short_win, "15.10")   # (20 - 15.10)    x 4 = +19.60
        square_off_position(short_loss, "12.00")  # (10 - 12)       x 1 =  -2.00

        self.assertEqual(get_realized_pnl(self.account_id), Decimal("46.60"))

    def test_partial_closes_are_counted_too(self):
        long_id = buy_stock(self.account_id, "NASDAQ:AMZN", 10, "99.99")["position"]["position_id"]
        short_id = sell_stock(self.account_id, "NYSE:IBM", 6, "20.01")["position"]["position_id"]
        results = [
            square_off_position(long_id, "101.11", quantity=3),
            square_off_position(short_id, "19.99", quantity=2),
            square_off_position(long_id, "97.77"),
        ]

        # same as adding up what each square off returned
        self.assertEqual(get_realized_pnl(self.account_id), sum(r["realized_pnl"] for r in results))

    def test_only_counts_the_given_account(self):
        mine = buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)["position"]["position_id"]
        theirs = buy_stock(self.other_id, "NASDAQ:AMZN", 1, 100)["position"]["position_id"]
        square_off_position(mine, 110)
        square_off_position(theirs, 50)

        self.assertEqual(get_realized_pnl(self.account_id), Decimal("10.00"))
        self.assertEqual(get_realized_pnl(self.other_id), Decimal("-50.00"))

    def test_since_and_until_limit_it_to_a_date_range(self):
        # +10 closed in March, +100 closed in June, +1000 closed in September
        for month, pnl in [(3, 10), (6, 100), (9, 1000)]:
            when = datetime(2026, month, 15, tzinfo=UTC)
            position_id = buy_stock(
                self.account_id, "NASDAQ:AMZN", 1, 100, entry_time=when - timedelta(days=1)
            )["position"]["position_id"]
            square_off_position(position_id, 100 + pnl, square_off_time=when)

        april = datetime(2026, 4, 1, tzinfo=UTC)
        july = datetime(2026, 7, 1, tzinfo=UTC)
        self.assertEqual(get_realized_pnl(self.account_id, since=april), Decimal("1100.00"))
        self.assertEqual(get_realized_pnl(self.account_id, until=july), Decimal("110.00"))
        self.assertEqual(get_realized_pnl(self.account_id, since=april, until=july), Decimal("100.00"))

    def test_both_ends_of_the_range_are_included(self):
        when = datetime(2026, 6, 15, tzinfo=UTC)
        position_id = buy_stock(
            self.account_id, "NASDAQ:AMZN", 1, 100, entry_time=when - timedelta(days=1)
        )["position"]["position_id"]
        square_off_position(position_id, 105, square_off_time=when)

        self.assertEqual(get_realized_pnl(self.account_id, since=when, until=when), Decimal("5.00"))

    def test_unknown_account_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            get_realized_pnl(999999)

    def test_since_and_until_must_be_datetimes(self):
        with self.assertRaises(ValueError):
            get_realized_pnl(self.account_id, since="2026-01-01")
        with self.assertRaises(ValueError):
            get_realized_pnl(self.account_id, until="2026-12-31")
