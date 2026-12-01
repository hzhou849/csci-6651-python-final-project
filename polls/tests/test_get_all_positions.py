"""
get_all_positions(account_id=None, ticker_id=None)

Returns the stocks currently held as a list of position dicts, sorted by
account_id, then ticker_id. Both filters are optional and can be combined.

    get_all_positions()                         # every account's holdings
    get_all_positions(account_id=1)             # account 1's portfolio
    get_all_positions(ticker_id="AMZN")         # everyone holding AMZN
    get_all_positions(account_id=1, ticker_id="amzn")

    st.dataframe(pd.DataFrame(get_all_positions(account_id=1)))

Fully sold stocks are not listed (their position is deleted).

Raises ValueError if ticker_id isn't a valid ticker.
"""

from decimal import Decimal

from django.test import TestCase

from polls.services import buy_stock, create_account, get_all_positions, sell_stock


class GetAllPositionsTest(TestCase):
    """
    Every test starts with:
      - Main account:  15 AMZN (10 @ 100 + 5 @ 130), 4 IBM @ 50, MSFT fully sold
      - Other account: 3 AMZN @ 125
    """

    def setUp(self):
        self.main_id = create_account("Main", initial_deposit=5000)["account_id"]
        self.other_id = create_account("Other", initial_deposit=5000)["account_id"]

        buy_stock(self.main_id, "AMZN", 10, 100)
        buy_stock(self.main_id, "AMZN", 5, 130)
        buy_stock(self.main_id, "IBM", 4, 50)
        buy_stock(self.main_id, "MSFT", 1, 300)
        sell_stock(self.main_id, "MSFT", 1, 310)
        buy_stock(self.other_id, "AMZN", 3, 125)

    def held(self, positions):
        return [(p["account_id"], p["ticker_id"], p["quantity"]) for p in positions]

    def test_returns_every_holding_sorted_by_account_then_ticker(self):
        self.assertEqual(self.held(get_all_positions()), [
            (self.main_id, "AMZN", 15),
            (self.main_id, "IBM", 4),
            (self.other_id, "AMZN", 3),
        ])

    def test_each_position_shows_its_averaged_price(self):
        amzn = get_all_positions(account_id=self.main_id, ticker_id="AMZN")[0]

        self.assertEqual(amzn["average_price"], Decimal("110.0000"))
        self.assertEqual(amzn["total_cost"], Decimal("1650.00"))

    def test_fully_sold_stocks_are_not_listed(self):
        self.assertEqual(get_all_positions(ticker_id="MSFT"), [])

    def test_filter_by_account(self):
        self.assertEqual(self.held(get_all_positions(account_id=self.other_id)),
                         [(self.other_id, "AMZN", 3)])

    def test_filter_by_ticker(self):
        self.assertEqual(self.held(get_all_positions(ticker_id=" amzn ")), [
            (self.main_id, "AMZN", 15),
            (self.other_id, "AMZN", 3),
        ])

    def test_filters_can_be_combined(self):
        self.assertEqual(self.held(get_all_positions(account_id=self.main_id, ticker_id="IBM")),
                         [(self.main_id, "IBM", 4)])

    def test_no_matches_returns_an_empty_list(self):
        self.assertEqual(get_all_positions(ticker_id="GE"), [])
        self.assertEqual(get_all_positions(account_id=999999), [])

    def test_bad_ticker_raises_value_error(self):
        with self.assertRaises(ValueError):
            get_all_positions(ticker_id="NASDAQ:AMZN")


class GetAllPositionsEmptyTest(TestCase):

    def test_returns_an_empty_list_when_nothing_is_held(self):
        self.assertEqual(get_all_positions(), [])
