"""
get_all_positions(status=None, account_id=None, stock_id=None)

Returns positions as a list of dicts, newest first (by entry_time).
Every filter is optional, and they can be combined.

    get_all_positions()                                      # everything
    get_all_positions(status="OPEN")                         # only open ones
    get_all_positions(account_id=1)                          # one account
    get_all_positions(stock_id="NASDAQ:AMZN")                # one stock
    get_all_positions(status="open", stock_id="nasdaq:amzn") # case doesn't matter

    st.dataframe(pd.DataFrame(get_all_positions(status="OPEN")))

Raises ValueError if status isn't "OPEN"/"CLOSED" or stock_id isn't
in EXCHANGE:TICKER form.
"""

from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from polls.services import buy_stock, create_account, get_all_positions, sell_stock, square_off_position


class GetAllPositionsTest(TestCase):
    """
    Every test starts with:
      - Main account:  AMZN bought 2 days ago (OPEN),
                       AMZN bought 1 day ago (CLOSED),
      - Other account: IBM shorted today (OPEN).
    """

    def setUp(self):
        now = timezone.now()
        self.main_id = create_account("Main", "USD", initial_deposit=5000)["account_id"]
        self.other_id = create_account("Other", "USD", initial_deposit=5000)["account_id"]

        self.amzn_open = buy_stock(
            self.main_id, "NASDAQ:AMZN", 10, 100, entry_time=now - timedelta(days=2)
        )["position"]["position_id"]

        self.amzn_closed = buy_stock(
            self.main_id, "NASDAQ:AMZN", 5, 120, entry_time=now - timedelta(days=1)
        )["position"]["position_id"]
        square_off_position(self.amzn_closed, 130)

        self.ibm_open = sell_stock(
            self.other_id, "NYSE:IBM", 3, 125, entry_time=now
        )["position"]["position_id"]

    def ids(self, positions):
        return [p["position_id"] for p in positions]

    def test_returns_every_position_newest_first(self):
        self.assertEqual(
            self.ids(get_all_positions()),
            [self.ibm_open, self.amzn_closed, self.amzn_open],
        )

    def test_each_position_has_all_its_details(self):
        closed = get_all_positions(status="CLOSED")[0]

        self.assertEqual(closed["stock_id"], "NASDAQ:AMZN")
        self.assertEqual(closed["account_id"], self.main_id)
        self.assertEqual(closed["side"], "BUY")
        self.assertEqual(closed["quantity"], 5)
        self.assertEqual(closed["entry_price"], Decimal("120.00"))
        self.assertEqual(closed["square_off_price"], Decimal("130.00"))

    def test_filter_by_status(self):
        self.assertEqual(self.ids(get_all_positions(status="OPEN")), [self.ibm_open, self.amzn_open])
        self.assertEqual(self.ids(get_all_positions(status="closed")), [self.amzn_closed])

    def test_filter_by_account(self):
        self.assertEqual(self.ids(get_all_positions(account_id=self.main_id)),
                         [self.amzn_closed, self.amzn_open])

    def test_filter_by_stock(self):
        self.assertEqual(self.ids(get_all_positions(stock_id="NASDAQ:AMZN")),
                         [self.amzn_closed, self.amzn_open])
        self.assertEqual(self.ids(get_all_positions(stock_id=" nyse:ibm ")), [self.ibm_open])

    def test_filters_can_be_combined(self):
        # e.g. "all OPEN AMZN positions of the Main account"
        result = get_all_positions(status="OPEN", account_id=self.main_id, stock_id="NASDAQ:AMZN")
        self.assertEqual(self.ids(result), [self.amzn_open])

    def test_no_matches_returns_an_empty_list(self):
        self.assertEqual(get_all_positions(stock_id="NYSE:GE"), [])
        self.assertEqual(get_all_positions(status="CLOSED", account_id=self.other_id), [])

    def test_bad_status_raises_value_error(self):
        with self.assertRaises(ValueError):
            get_all_positions(status="PENDING")

    def test_bad_stock_id_raises_value_error(self):
        with self.assertRaises(ValueError):
            get_all_positions(stock_id="AMZN")


class GetAllPositionsEmptyTest(TestCase):

    def test_returns_an_empty_list_when_there_are_no_positions(self):
        self.assertEqual(get_all_positions(), [])
