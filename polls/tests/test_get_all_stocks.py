"""
get_all_stocks()

Returns every stock in the Stock table as a list of dicts, sorted by ticker_id:
    [{"ticker_id", "stock_name"}, ...]

    for stock in get_all_stocks():
        print(stock["ticker_id"], stock["stock_name"])
"""

from django.test import TestCase

from polls.services import buy_stock, create_account, get_all_stocks, get_or_create_stock


class GetAllStocksTest(TestCase):

    def test_returns_every_stock_sorted_by_ticker(self):
        get_or_create_stock("IBM")
        get_or_create_stock("AMZN")

        self.assertEqual([s["ticker_id"] for s in get_all_stocks()], ["AMZN", "IBM"])

    def test_stocks_added_by_buying_show_up_too(self):
        account_id = create_account("Main", initial_deposit=1000)["account_id"]
        buy_stock(account_id, "AMZN", 1, 100, stock_name="Amazon")

        self.assertEqual(get_all_stocks(), [{"ticker_id": "AMZN", "stock_name": "Amazon"}])

    def test_returns_an_empty_list_when_there_are_no_stocks(self):
        self.assertEqual(get_all_stocks(), [])
