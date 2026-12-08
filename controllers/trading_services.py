"""
Transactions wrapper class to help the GUI and invokes 
"""
from __future__ import annotations # To allow large dict{} types

from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
from polls.models import Account, CTransaction, Position, Stock
from polls.services.account_service import create_account, deposit, withdraw, get_account
from polls.services.position_service import get_all_positions, get_position, buy_stock, sell_stock
from controllers.yf_stock import *
import time
import re
from typing import List,  Any

# Exception handling
from config.exceptions import TradeError, AccountInfoError
from config.helpers import validate_ticker

from config.logger import get_logger

logger = get_logger(__name__)

    
class TradingServices():
    """
    Trading services for the GUI front end
    """

    @staticmethod
    def _validate_account(account_id: int):
        if account_id is None or account_id <= 0:
            raise AccountInfoError("Invalid or missing account id")


    def create_account(self,name:str, initial_amt=0):
        """
        Creates a new trading account

        Args:
            name: The name for the account
            intial_deposit: The initial amount to deposit in account

        Returns:
            the account_id number; 
        """
        if name is None:
            raise AccountInfoError("Invalid account name")

        
        acct_id = create_account(name, initial_deposit=initial_amt)["account_id"]
        time.sleep(3) # TIme delay seems to be required to successfuly create the account

        return acct_id


    def get_account_info(self, account_id) -> dict[str, any]:
        """
        Returns a current account specs

        """
        return get_account(account_id)



    def deposit(self, account_id:int, amount:float) -> dict[str, any]:
        """
        deposit cash into account_id

        Args:
            account_id: the account to deposit funds into
            amount: amount to deposit

        Returns: 
             Account dictionary[acct_id, amount ]
        """

        self._validate_account(account_id)

        return deposit( account_id, amount )
    

    def withdraw(self, account_id:int, amount:float) -> dict[str, any]:
        """
        withdraws funds into account_id

        Args:
                account_id: the account to withdraw funds into
                amount: amount to withdraw

        Returns: 
                Account dictionary[acct_id, amount ]
        """

        self._validate_account(account_id)
        
        return withdraw( account_id, amount )



    def get_current_price(self, ticker:str) -> float:
        """
        Returns the latest price for a stock ticker, rounded to 2 decimals
        """
        validate_ticker(ticker)
        return round(yf.Ticker(ticker).fast_info.last_price, 2)


    def get_price_history(self, ticker:str, period: HistoryPeriod = HistoryPeriod.MONTH_1) -> list[dict[str, Any]]:
        """
        Returns the daily closing prices for a ticker in chart series format

        Returns:
            [{"id": TICKER, "values": [{"label": "YYYY-MM-DD", "value": close}, ...]}]
        """

        if ( period == HistoryPeriod.YEAR_1 ):
            history = YfStock(ticker).get_history(period, interval=HistoryPeriod.MONTH_1)
        elif ( period == HistoryPeriod.YEAR_5 or period == HistoryPeriod.MAX):
            history = YfStock(ticker).get_history(period, interval=HistoryPeriod.MONTH_3)
        else:
            history = YfStock(ticker).get_history(period)


        values = [
            {"label": date.strftime("%Y-%m-%d"), "value": round(float(close), 2)}
            for date, close in history["Close"].items() ]
        
        return [{"id": ticker.upper(), "values": values}]


    def get_portfolio_history(self, account_id:int, period: HistoryPeriod = HistoryPeriod.DAYS_5) -> list[dict[str, Any]]:
        """
        Returns the daily closing price history of every stock the account holds,
        in chart series format (one series per ticker)

        Returns:
            [{"id": TICKER, "values": [{"label": "YYYY-MM-DD", "value": close}, ...]}, ...]
        """
        series = []
        for position in self.get_account_positions(account_id):
            series.extend(self.get_price_history(position["ticker_id"], period))
        return series


    def buy(self, account_id:int , ticker:str, quantity:int) -> dict[str, any]:
        """
        Buys a stock at current price for the specified account. 

        Args:
            account_id: The account id 
            ticker: stock ticker symbol
            quantity: the volume to buy

        Returns:
            Position list 
        """
        
        self._validate_account(account_id)
        validate_ticker(ticker)
    
        current_price = self.get_current_price(ticker)

        if current_price < 0 and not isinstance(int, float):
            raise TradeError(f"invalid price for stock ticker: {ticker}; val:{current_price}")

        buy_stock(account_id, ticker, quantity, current_price )



    def sell(self, account_id:int, ticker:str, quantity:int) ->dict[str, any]:
        """
        Sell stock from an account

        Args:
            account_id: The account id 
            ticker: stock ticker symbol
            quantity: the volume to sell

        Returns:
            Dictionary {position, account{}, realized_potential}
        """
        self._validate_account(account_id)
        validate_ticker(ticker)


        current_price = self.get_current_price(ticker)
        logger.info(current_price)

        if current_price < 0 and not isinstance(int, float):
            raise TradeError(f"invalid price for stock ticker: {ticker}; val:{current_price}")

        status = sell_stock(account_id, ticker, quantity, current_price)

        return status


    
    def get_stock(self, account_id, ticker:str) -> dict[str, any]:
        """
        Returns the company name, current price, and the account's holdings of a stock

        Args:
            account_id: the account whose holdings to show
            ticker: stock ticker symbol

        Returns:
            dict with ticker, name, current_price, quantity, market_value, avg_cost
            (quantity, market_value and avg_cost are 0 / None when nothing is held)
        """
        validate_ticker(ticker)
        ticker = ticker.strip().upper()

        name = YfStock(ticker).get_company_info()["name"]
        current_price = self.get_current_price(ticker)

        position = get_position(account_id, ticker)
        quantity = position["quantity"] if position else 0
        avg_cost = position["average_price"] if position else None

        return {
            "ticker": ticker,
            "name": name,
            "current_price": current_price,
            "quantity": quantity,
            "market_value": round(current_price * quantity, 2),
            "avg_cost": avg_cost,
        }

    def get_account_positions(self, account_id) -> dict[str, any]:
        """
        Returns: All stocks held by the current account_id [ticker_id, quantity]

        """

        self._validate_account(account_id)
        return get_all_positions(account_id)


    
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

        if 0 == portfolio_total:
            return []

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


    def get_key_stats(self, ticker:str) -> list[str, any]:
        """
        Wrapper to get key stock page stats

        Args:
            Ticker: Ticker symbol for stock

        Returns:
            dict[marketcap, peRatio, divYield, avgVol, high/low, openPrice, vol, 52High/Low]
        """

        key_stats = YfStock(ticker).key_statistics()
        logger.info(f"key_stat: {key_stats.get("marketCap")}")

        return key_stats


    def get_news(self, ticker:str, count:int) -> list[dict[str, any]]:
        """
        Wrapper to retrieve news for stock

        Args:
            ticker: stock ticker symbol
            count: the number of articles to return
        
        Returns:
            List of dict[id, title, summary, pubDate, thumbnail]
        """
        news_articles = YfStock(ticker).get_latest_news(3)

        logger.info(news_articles)
        
        return news_articles