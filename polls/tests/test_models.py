"""
Basic checks on the models themselves (not the services).
"""

from django.test import TestCase

from polls.models import Stock


class StockModelTest(TestCase):

    def test_create_stock(self):
        stock = Stock.objects.create(
            stock_id="NASDAQ:AMZN",
            exchange="NASDAQ",
            ticker="AMZN",
            stock_name="Amazon",
        )

        actual_stock = Stock.objects.get(stock_id="NASDAQ:AMZN")

        self.assertEqual(stock.stock_id, actual_stock.stock_id)
        self.assertEqual(actual_stock.stock_name, "Amazon")

    def test_database_starts_empty(self):
        # AMZN from the test above was rolled back
        self.assertEqual(Stock.objects.count(), 0)
