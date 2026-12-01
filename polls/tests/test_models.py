"""
Basic checks on the models themselves (not the services).
"""

from django.test import TestCase

from polls.models import Stock


class StockModelTest(TestCase):

    def test_create_stock(self):
        stock = Stock.objects.create(
            ticker_id="AMZN",
            stock_name="Amazon",
        )

        actual_stock = Stock.objects.get(ticker_id="AMZN")

        self.assertEqual(stock.ticker_id, actual_stock.ticker_id)
        self.assertEqual(actual_stock.stock_name, "Amazon")

    def test_database_starts_empty(self):
        # AMZN from the test above was rolled back
        self.assertEqual(Stock.objects.count(), 0)
