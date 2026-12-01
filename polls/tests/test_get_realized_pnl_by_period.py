"""
get_realized_pnl_by_period(account_id, now=None)

Returns the account's realized profit (+) or loss (-) for common periods,
based on when each sale happened:

    get_realized_pnl_by_period(1)
    # {
    #     "1M":  last 1 month,
    #     "3M":  last 3 months,
    #     "6M":  last 6 months,
    #     "1Y":  last 12 months,
    #     "YTD": since Jan 1 of this year,
    #     "ALL": all time,
    # }

Each value is a Decimal with 2 decimals. `now` is optional: the date to
count back from (defaults to right now).

"3 months before May 31" is Feb 28 (or Feb 29 in a leap year).

Raises ValueError if the account doesn't exist or now isn't a datetime.
"""

from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

from django.test import TestCase

from polls.services import buy_stock, create_account, get_realized_pnl_by_period, sell_stock
from polls.services.position_service import _months_ago

UTC = dt_timezone.utc
PERIODS = ["1M", "3M", "6M", "1Y", "YTD", "ALL"]


class GetRealizedPnlByPeriodTest(TestCase):
    """
    Every test counts back from NOW = Nov 25, 2026, with these sales:

        sold on        P&L        in which periods?
        2026-11-20       +1       1M 3M 6M 1Y YTD ALL
        2026-09-01      +10          3M 6M 1Y YTD ALL
        2026-07-01      -50             6M 1Y YTD ALL
        2026-01-15    +1000                1Y YTD ALL
        2025-12-01   +10000                1Y     ALL
        2024-06-01  +100000                       ALL
    """

    NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)

    def setUp(self):
        self.account_id = create_account("Main", initial_deposit=100000)["account_id"]
        for sold_on, pnl in [
            (datetime(2026, 11, 20, tzinfo=UTC), 1),
            (datetime(2026, 9, 1, tzinfo=UTC), 10),
            (datetime(2026, 7, 1, tzinfo=UTC), -50),
            (datetime(2026, 1, 15, tzinfo=UTC), 1000),
            (datetime(2025, 12, 1, tzinfo=UTC), 10000),
            (datetime(2024, 6, 1, tzinfo=UTC), 100000),
        ]:
            self.trade(sold_on, pnl)

    def trade(self, sold_on, pnl):
        """Buy 1 share at 100 the day before, then sell it at 100 + pnl."""
        buy_stock(self.account_id, "AMZN", 1, 100, trade_time=sold_on - timedelta(days=1))
        sell_stock(self.account_id, "AMZN", 1, 100 + pnl, trade_time=sold_on)

    def test_returns_the_total_for_every_period(self):
        self.assertEqual(get_realized_pnl_by_period(self.account_id, now=self.NOW), {
            "1M": Decimal("1.00"),
            "3M": Decimal("11.00"),
            "6M": Decimal("-39.00"),
            "1Y": Decimal("10961.00"),
            "YTD": Decimal("961.00"),
            "ALL": Decimal("110961.00"),
        })

    def test_a_sale_exactly_at_the_start_of_a_period_is_counted(self):
        self.trade(datetime(2026, 8, 25, 12, 0, tzinfo=UTC), 5)  # exactly 3 months before NOW
        self.assertEqual(get_realized_pnl_by_period(self.account_id, now=self.NOW)["3M"], Decimal("16.00"))

    def test_shares_still_held_are_not_counted(self):
        buy_stock(self.account_id, "AMZN", 1, 100)  # bought, not sold
        self.assertEqual(get_realized_pnl_by_period(self.account_id, now=self.NOW)["ALL"], Decimal("110961.00"))

    def test_an_account_with_no_sales_gets_zero_everywhere(self):
        other_id = create_account("Other", initial_deposit=1000)["account_id"]
        self.assertEqual(
            get_realized_pnl_by_period(other_id, now=self.NOW),
            {period: Decimal("0.00") for period in PERIODS},
        )

    def test_now_defaults_to_right_now(self):
        self.assertEqual(set(get_realized_pnl_by_period(self.account_id)), set(PERIODS))

    def test_unknown_account_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            get_realized_pnl_by_period(999999)

    def test_now_must_be_a_datetime(self):
        with self.assertRaises(ValueError):
            get_realized_pnl_by_period(self.account_id, now="2026-11-25")


class MonthsAgoTest(TestCase):
    """_months_ago is the helper that works out where each period starts."""

    def test_counts_back_whole_months(self):
        self.assertEqual(_months_ago(datetime(2026, 11, 25, 9, tzinfo=UTC), 3),
                         datetime(2026, 8, 25, 9, tzinfo=UTC))
        self.assertEqual(_months_ago(datetime(2026, 3, 15, tzinfo=UTC), 6),
                         datetime(2025, 9, 15, tzinfo=UTC))
        self.assertEqual(_months_ago(datetime(2026, 2, 10, tzinfo=UTC), 12),
                         datetime(2025, 2, 10, tzinfo=UTC))

    def test_day_is_clamped_to_the_end_of_a_shorter_month(self):
        self.assertEqual(_months_ago(datetime(2026, 5, 31, tzinfo=UTC), 3),
                         datetime(2026, 2, 28, tzinfo=UTC))
        self.assertEqual(_months_ago(datetime(2024, 5, 31, tzinfo=UTC), 3),  # leap year
                         datetime(2024, 2, 29, tzinfo=UTC))
