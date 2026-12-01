"""
get_or_create_stock(ticker_id, stock_name=None)

Returns the stock as a dict, adding it to the Stock table first if it's new:
    {"ticker_id", "stock_name"}

    stock = get_or_create_stock("AMZN", "Amazon.com, Inc.")

- ticker_id: just the ticker, e.g. "AMZN" or "BRK.B" (case doesn't matter).
  Up to 10 letters / digits / "." / "-". No exchange (not "NASDAQ:AMZN").
- stock_name: only saved when the stock is NEW; defaults to the ticker.
- Calling it again for a stock that already exists never makes a duplicate.

buy_stock calls this for you, so you usually don't need it.

Raises ValueError if ticker_id isn't a valid ticker.
"""

from django.test import TestCase

from polls.models import Stock
from polls.services import get_or_create_stock


class GetOrCreateStockTest(TestCase):

    def test_adds_a_new_stock(self):
        stock = get_or_create_stock("AMZN", "Amazon.com, Inc.")

        self.assertEqual(stock, {"ticker_id": "AMZN", "stock_name": "Amazon.com, Inc."})
        self.assertEqual(Stock.objects.count(), 1)

    def test_ticker_is_cleaned_up_and_uppercased(self):
        self.assertEqual(get_or_create_stock(" amzn ")["ticker_id"], "AMZN")

    def test_tickers_with_a_dot_or_dash_are_fine(self):
        self.assertEqual(get_or_create_stock("BRK.B")["ticker_id"], "BRK.B")
        self.assertEqual(get_or_create_stock("BF-B")["ticker_id"], "BF-B")

    def test_name_defaults_to_the_ticker(self):
        self.assertEqual(get_or_create_stock("AMZN")["stock_name"], "AMZN")

    def test_existing_stock_is_returned_not_duplicated(self):
        get_or_create_stock("AMZN", "Amazon")

        again = get_or_create_stock("amzn", "Different Name")

        self.assertEqual(again["stock_name"], "Amazon")  # the new name is ignored
        self.assertEqual(Stock.objects.count(), 1)

    def test_bad_tickers_raise_value_error(self):
        bad_tickers = [
            "",               # empty
            None,             # missing
            123,              # not a string
            "NASDAQ:AMZN",    # exchanges aren't used any more
            "AM ZN",          # space inside
            ".AMZN",          # must start with a letter or digit
            "TOOLONGTICKER",  # over 10 characters
        ]
        for ticker_id in bad_tickers:
            with self.subTest(ticker_id=ticker_id):
                with self.assertRaises(ValueError):
                    get_or_create_stock(ticker_id)

        self.assertEqual(Stock.objects.count(), 0)
