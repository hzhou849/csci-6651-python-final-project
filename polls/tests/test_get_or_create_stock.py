"""
get_or_create_stock(stock_id, stock_name=None)

Returns the stock as a dict, adding it to the Stock table first if it's new:
    {"stock_id", "exchange", "ticker", "stock_name"}

    stock = get_or_create_stock("NASDAQ:AMZN", "Amazon.com, Inc.")

- stock_id: "EXCHANGE:TICKER" (case doesn't matter). exchange and ticker are
  taken from it: "NASDAQ:AMZN" -> exchange "NASDAQ", ticker "AMZN".
- stock_name: only saved when the stock is NEW; defaults to the ticker.
- Calling it again for a stock that already exists never makes a duplicate.

buy_stock and sell_stock call this for you, so you usually don't need it.

Raises ValueError if stock_id isn't in EXCHANGE:TICKER form.
"""

from django.test import TestCase

from polls.models import Stock
from polls.services import get_or_create_stock


class GetOrCreateStockTest(TestCase):

    def test_adds_a_new_stock_and_splits_the_id_into_exchange_and_ticker(self):
        stock = get_or_create_stock("NASDAQ:AMZN", "Amazon.com, Inc.")

        self.assertEqual(stock, {
            "stock_id": "NASDAQ:AMZN",
            "exchange": "NASDAQ",
            "ticker": "AMZN",
            "stock_name": "Amazon.com, Inc.",
        })
        self.assertEqual(Stock.objects.count(), 1)

    def test_id_is_cleaned_up_and_uppercased(self):
        stock = get_or_create_stock(" nasdaq:amzn ")
        self.assertEqual(stock["stock_id"], "NASDAQ:AMZN")

    def test_name_defaults_to_the_ticker(self):
        self.assertEqual(get_or_create_stock("NYSE:BRK.B")["stock_name"], "BRK.B")

    def test_existing_stock_is_returned_not_duplicated(self):
        get_or_create_stock("NASDAQ:AMZN", "Amazon")

        again = get_or_create_stock("NASDAQ:AMZN", "Different Name")

        self.assertEqual(again["stock_name"], "Amazon")  # the new name is ignored
        self.assertEqual(Stock.objects.count(), 1)

    def test_bad_stock_ids_raise_value_error(self):
        bad_ids = [
            "",                       # empty
            None,                     # missing
            "AMZN",                   # no exchange
            "NASDAQ:",                # no ticker
            ":AMZN",                  # no exchange
            "NAS DAQ:AMZN",           # space inside
            "NASDAQ:AMZN:X",          # two colons
            "TOOLONGEXCHANGE:AMZN",   # exchange over 10 characters
            "NASDAQ:TOOLONGTICKER",   # ticker over 10 characters
        ]
        for stock_id in bad_ids:
            with self.subTest(stock_id=stock_id):
                with self.assertRaises(ValueError):
                    get_or_create_stock(stock_id)

        self.assertEqual(Stock.objects.count(), 0)
