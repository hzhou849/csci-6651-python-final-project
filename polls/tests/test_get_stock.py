"""
get_stock(stock_id)

Returns one stock as a dict, or None if it isn't in the Stock table yet:
    {"stock_id", "exchange", "ticker", "stock_name"}

    stock = get_stock("NASDAQ:AMZN")
    if stock is None:
        print("we've never traded AMZN")

Raises ValueError if stock_id isn't in EXCHANGE:TICKER form.
"""

from django.test import TestCase

from polls.services import get_or_create_stock, get_stock


class GetStockTest(TestCase):

    def test_returns_the_stock_as_a_dict(self):
        get_or_create_stock("NASDAQ:AMZN", "Amazon")

        self.assertEqual(get_stock("NASDAQ:AMZN"), {
            "stock_id": "NASDAQ:AMZN",
            "exchange": "NASDAQ",
            "ticker": "AMZN",
            "stock_name": "Amazon",
        })

    def test_case_does_not_matter(self):
        get_or_create_stock("NASDAQ:AMZN")
        self.assertEqual(get_stock("nasdaq:amzn")["ticker"], "AMZN")

    def test_returns_none_when_the_stock_is_not_in_the_table(self):
        self.assertIsNone(get_stock("NASDAQ:AMZN"))

    def test_bad_stock_id_raises_value_error(self):
        with self.assertRaises(ValueError):
            get_stock("AMZN")
