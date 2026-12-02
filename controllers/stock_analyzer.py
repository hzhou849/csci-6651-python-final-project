
from __future__ import annotations # To allow large dict{} types

import yfinance as yf
import datetime
from decimal import Decimal
from typing import List,  Any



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

        sector_tally = {} # Dictionary to hold unique sectors and their total price

        # Get the entire portfolio total
        portfolio_total = sum([item["total_cost"] for item in stock_list])
        print(portfolio_total)

        # Organize the total price by sector
        for stock in stock_list:
            # Get the sector from yfinance
            sec = yf.Ticker(stock["ticker_id"]).info.get("sector")
            cost = stock["total_cost"]
            sector_tally[sec] = sector_tally.get(sec, 0) + cost

        sec_percent_list = []
        for key, val in sector_tally.items():
            sec_percent_list.append({key:float(val / portfolio_total) * 100 })
        
        return sec_percent_list

