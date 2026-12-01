"""
get_stock(ticker_id)

Returns one stock as a dict, or None if it isn't in the Stock table yet:
    {"ticker_id", "stock_name"}

    stock = get_stock("AMZN")
    if stock is None:
        print("we've never traded AMZN")

Raises ValueError if ticker_id isn't a valid ticker.
"""

from django.test import TestCase

from polls.services import get_or_create_stock, get_stock


class GetStockTest(TestCase):

    def test_returns_the_stock_as_a_dict(self):
        get_or_create_stock("AMZN", "Amazon")

        self.assertEqual(get_stock("AMZN"), {"ticker_id": "AMZN", "stock_name": "Amazon"})

    def test_case_does_not_matter(self):
        get_or_create_stock("AMZN")
        self.assertEqual(get_stock("amzn")["ticker_id"], "AMZN")

    def test_returns_none_when_the_stock_is_not_in_the_table(self):
        self.assertIsNone(get_stock("AMZN"))

    def test_bad_ticker_raises_value_error(self):
        with self.assertRaises(ValueError):
            get_stock("NASDAQ:AMZN")
