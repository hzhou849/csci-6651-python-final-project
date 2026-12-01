
from __future__ import annotations # To allow large dict{} types

import yfinance as yf
import datetime
from decimal import Decimal
from typing import List,  Any

# def calc_price_diff(stock:yfinance.ticker.Ticker) -> tuple(str, str):
#     """
#     Placeholder to calculate total loss/gain 
#     """


def get_sector(sym:str)->str:
    """
    Helper function to simulate sector data for limited network preventing 
    yfinance api access
    """
    match sym:
        case "NVDA":
            return "tech"
        case "AMD":
            return "tech"
        case "AMZN":
            return "tech"
        case "CHWY":
            return "food"
        case "DVN":
            return "energy"
        case "CLF":
            return "resources"
        case _: # Default
            return "unknown"



class StockAnalyzer():
    """
    Stock analyzer controller class for various tools to help get and calculate data from database 
    to be used by the GUI side.
    """

    def get_sector_percent(self, stock_list: list[dict[int, Any]]) -> list[dict[str, float]]:
        """
        Gets the sector:% breakdown by calculating the total price of each sector divided
        by the total portfolio value

        Args:
            stock_list: list of held stocks from calling services.get_all_positions()
        
        Returns:
            list[dict[sector, %]]
        """

        sector_tally = {}

        # Get the entire portfolio total
        portfolio_total = sum([item["total_cost"] for item in stock_list])
        print(portfolio_total)

        # Organize the total price by sector
        for stock in stock_list:

            # TODO: Remove once tested
            # SPoofing results for now for limited network access
            # sec = get_sector(stock["ticker_id"]) 

            # Get the sector from yfinance
            sec = yf.Ticker(stock["ticker_id"]).info.get("sector")
            cost = stock["total_cost"]
            sector_tally[sec] = sector_tally.get(sec, 0) + cost

        sec_percent_list = []
        for key, val in sector_tally.items():
            sec_percent_list.append({key:float(val / portfolio_total) * 100 })
        
        return sec_percent_list




# Example of how to use get_sectors_percent()
# when calling get_all_positions(account_id) you should get:
# position = [
#     {'account_id': 1, 'ticker_id': 'AMD', 'quantity': 5, 'average_price': Decimal('168.5000'), 'total_cost': Decimal('842.50'), 'opened_at': datetime.datetime(2026, 12, 1, 18, 4, 3, 429056, tzinfo=datetime.timezone.utc), 'updated_at': datetime.datetime(2026, 12, 1, 18, 4, 3, 429056, tzinfo=datetime.timezone.utc)}, 
#     {'account_id': 1, 'ticker_id': 'AMZN', 'quantity': 3, 'average_price': Decimal('150.1300'), 'total_cost': Decimal('450.39'), 'opened_at': datetime.datetime(2026, 12, 1, 18, 4, 3, 379551, tzinfo=datetime.timezone.utc), 'updated_at': datetime.datetime(2026, 12, 1, 18, 4, 3, 379551, tzinfo=datetime.timezone.utc)}, 
#     {'account_id': 1, 'ticker_id': 'CHWY', 'quantity': 5, 'average_price': Decimal('168.5000'), 'total_cost': Decimal('842.50'), 'opened_at': datetime.datetime(2026, 12, 1, 18, 4, 3, 399083, tzinfo=datetime.timezone.utc), 'updated_at': datetime.datetime(2026, 12, 1, 18, 4, 3, 399083, tzinfo=datetime.timezone.utc)}, 
#     {'account_id': 1, 'ticker_id': 'CLF', 'quantity': 8, 'average_price': Decimal('168.5000'), 'total_cost': Decimal('1348.00'), 'opened_at': datetime.datetime(2026, 12, 1, 18, 4, 3, 418662, tzinfo=datetime.timezone.utc), 'updated_at': datetime.datetime(2026, 12, 1, 18, 4, 3, 418662, tzinfo=datetime.timezone.utc)}, 
#     {'account_id': 1, 'ticker_id': 'DVN', 'quantity': 9, 'average_price': Decimal('168.5000'), 'total_cost': Decimal('1516.50'), 'opened_at': datetime.datetime(2026, 12, 1, 18, 4, 3, 407756, tzinfo=datetime.timezone.utc), 'updated_at': datetime.datetime(2026, 12, 1, 18, 4, 3, 407756, tzinfo=datetime.timezone.utc)}, 
#     {'account_id': 1, 'ticker_id': 'NVDA', 'quantity': 10, 'average_price': Decimal('168.5000'), 'total_cost': Decimal('1685.00'), 'opened_at': datetime.datetime(2026, 12, 1, 18, 4, 3, 390248, tzinfo=datetime.timezone.utc), 'updated_at': datetime.datetime(2026, 12, 1, 18, 4, 3, 390248, tzinfo=datetime.timezone.utc)}
# ]

# result = get_sector_percent(position)

# for item in result:
#     print(item)