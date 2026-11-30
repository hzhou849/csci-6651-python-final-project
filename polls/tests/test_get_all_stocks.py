"""
get_all_stocks()

Returns every stock in the Stock table as a list of dicts, sorted by stock_id:
    [{"stock_id", "exchange", "ticker", "stock_name"}, ...]

    for stock in get_all_stocks():
        print(stock["stock_id"], stock["stock_name"])
"""

from django.test import TestCase

from polls.services import buy_stock, create_account, get_all_stocks, get_or_create_stock


class GetAllStocksTest(TestCase):

    def test_returns_every_stock_sorted_by_id(self):
        get_or_create_stock("NYSE:IBM")
        get_or_create_stock("NASDAQ:AMZN")

        self.assertEqual(
            [s["stock_id"] for s in get_all_stocks()],
            ["NASDAQ:AMZN", "NYSE:IBM"],
        )

    def test_stocks_added_by_buying_show_up_too(self):
        account_id = create_account("Main", "USD", initial_deposit=1000)["account_id"]
        buy_stock(account_id, "NASDAQ:AMZN", 1, 100, stock_name="Amazon")

        self.assertEqual(get_all_stocks(), [{
            "stock_id": "NASDAQ:AMZN",
            "exchange": "NASDAQ",
            "ticker": "AMZN",
            "stock_name": "Amazon",
        }])

    def test_returns_an_empty_list_when_there_are_no_stocks(self):
        self.assertEqual(get_all_stocks(), [])
