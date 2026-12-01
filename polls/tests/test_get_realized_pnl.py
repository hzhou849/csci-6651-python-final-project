"""
get_realized_pnl(account_id, since=None, until=None)

Returns the total profit (+) or loss (-) from the account's SALES, as a
Decimal with 2 decimals. Shares still held are not counted.

    get_realized_pnl(1)                                # all time
    get_realized_pnl(1, since=start)                   # sales on/after start
    get_realized_pnl(1, since=start, until=end)        # between two datetimes (both included)

Each sale's profit is worked out by sell_stock at the position's average
price and saved on its SELL transaction; this adds those up.

Raises ValueError if the account doesn't exist or since/until aren't datetimes.
"""

from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

from django.test import TestCase

from polls.services import buy_stock, create_account, get_realized_pnl, sell_stock

UTC = dt_timezone.utc


class GetRealizedPnlTest(TestCase):

    def setUp(self):
        self.account_id = create_account("Main", initial_deposit=5000)["account_id"]
        self.other_id = create_account("Other", initial_deposit=5000)["account_id"]

    def test_zero_when_nothing_has_been_sold(self):
        self.assertEqual(get_realized_pnl(self.account_id), Decimal("0.00"))

    def test_shares_still_held_are_not_counted(self):
        buy_stock(self.account_id, "AMZN", 5, 100)
        self.assertEqual(get_realized_pnl(self.account_id), Decimal("0.00"))

    def test_adds_up_profits_and_losses_from_every_sale(self):
        buy_stock(self.account_id, "AMZN", 10, 100)
        buy_stock(self.account_id, "AMZN", 10, 120)   # 20 AMZN @ 110 average
        buy_stock(self.account_id, "IBM", 4, 50.50)

        sell_stock(self.account_id, "AMZN", 5, 130.25)  # 5 x (130.25 - 110) = +101.25
        sell_stock(self.account_id, "AMZN", 3, 100.00)  # 3 x (100 - 110)    =  -30.00
        sell_stock(self.account_id, "IBM", 4, 40.00)    # 4 x (40 - 50.50)   =  -42.00

        self.assertEqual(get_realized_pnl(self.account_id), Decimal("29.25"))

    def test_matches_the_sum_of_what_each_sale_returned(self):
        buy_stock(self.account_id, "AMZN", 3, 99.99)
        buy_stock(self.account_id, "AMZN", 4, 101.37)
        results = [
            sell_stock(self.account_id, "AMZN", 2, 105.55),
            sell_stock(self.account_id, "AMZN", 5, 97.13),
        ]
        self.assertEqual(get_realized_pnl(self.account_id), sum(r["realized_pnl"] for r in results))

    def test_only_counts_the_given_account(self):
        buy_stock(self.account_id, "AMZN", 1, 100)
        buy_stock(self.other_id, "AMZN", 1, 100)
        sell_stock(self.account_id, "AMZN", 1, 110)
        sell_stock(self.other_id, "AMZN", 1, 50)

        self.assertEqual(get_realized_pnl(self.account_id), Decimal("10.00"))
        self.assertEqual(get_realized_pnl(self.other_id), Decimal("-50.00"))

    def test_since_and_until_limit_it_to_a_date_range(self):
        # +10 sold in March, +100 sold in June, +1000 sold in September
        for month, pnl in [(3, 10), (6, 100), (9, 1000)]:
            sold_at = datetime(2026, month, 15, tzinfo=UTC)
            buy_stock(self.account_id, "AMZN", 1, 100, trade_time=sold_at - timedelta(days=1))
            sell_stock(self.account_id, "AMZN", 1, 100 + pnl, trade_time=sold_at)

        april = datetime(2026, 4, 1, tzinfo=UTC)
        july = datetime(2026, 7, 1, tzinfo=UTC)
        self.assertEqual(get_realized_pnl(self.account_id, since=april), Decimal("1100.00"))
        self.assertEqual(get_realized_pnl(self.account_id, until=july), Decimal("110.00"))
        self.assertEqual(get_realized_pnl(self.account_id, since=april, until=july), Decimal("100.00"))

    def test_both_ends_of_the_range_are_included(self):
        sold_at = datetime(2026, 6, 15, tzinfo=UTC)
        buy_stock(self.account_id, "AMZN", 1, 100, trade_time=sold_at - timedelta(days=1))
        sell_stock(self.account_id, "AMZN", 1, 105, trade_time=sold_at)

        self.assertEqual(get_realized_pnl(self.account_id, since=sold_at, until=sold_at), Decimal("5.00"))

    def test_unknown_account_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            get_realized_pnl(999999)

    def test_since_and_until_must_be_datetimes(self):
        with self.assertRaises(ValueError):
            get_realized_pnl(self.account_id, since="2026-01-01")
        with self.assertRaises(ValueError):
            get_realized_pnl(self.account_id, until="2026-12-31")
