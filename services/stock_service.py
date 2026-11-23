"""
yFinance service interface class


file: stock_service.py

Stock service class to retrive stock information form yFinance

"""

import re
import yfinance as yf
import pandas as pd
from enum import Enum, StrEnum


# --- Error handling ---
class StockServiceError(Exception):
    """Base exception for stock data retrieval errors."""
    pass
class InvalidTickerError(StockServiceError):
    """Raised when ticker symbol input is invalid"""
    pass
class StockDataError(StockServiceError):
    """Raised when historical data cannot be retrieved."""
    pass


# --- Enums ---
class HistoryPeriod(StrEnum):
    """
    history period values
    """
    DAYS_1  = "1d"
    DAYS_5  = "5d"
    MONTH_1 = "1mo"
    MONTH_3 = "3mo"
    MONTH_6 = "6mo"
    YEAR_1  = "1y"
    YEAR_5  = "5y"
    MAX     = "max"


# --- Class ---
class StockService:
    """
    Stock service interface class to retrieve stock data from yFinance

    Args:
        ticker - stock ticker symbol to inquiry.
    """

    def __init__(self, ticker:str):

        self.ticker = ticker.strip().upper()

        if not re.fullmatch( r"[A-Z0-9^][A-Z0-9.-]{0,19}", self.ticker):
            raise InvalidTickerError("Invalid ticker symbol format")

        self.stock = yf.Ticker(self.ticker)
    


    def get_history(self, period: HistoryPeriod, interval: HistoryPeriod=HistoryPeriod.DAYS_1) -> pd.DataFrame:
        """
        Retrieves the stock history for a given period.

        Args:
            period - the time period enum amount of history to receive.
            interval - the interval within the given time period search. Default is 1day
        Returns:
            Pandas DataFrame object of specified period.
        """
        try:
            history = self.stock.history(period=period, interval=interval, auto_adjust=True)

        except Exception as err:
            raise StockDataError(f"Failed to retrieve data for : {self.ticker}") from err

        if history.empty:
            raise StockDataError(f"No valid data available for: {self.ticker}")

        # history = history.copy

        history = history.dropna( subset=["Open", "High", "Low", "Close"])
        
        return history


    def get_comapny_info(self) -> dict:
        """
        Gets the company infomration 

        Returns:
            dict{} with ticker, name, sector, industry, market_cap, description
        """

        info = self.stock.get_info()

        pass


    def some_func( arg1:int, arg2:str...argX:any) -> <return_type>:
        """
        Description of what you want this fucntion to do
        """



    def get_latest_news(self, count:int) ->list[dict[str, any]]:
        """
        Retrieves the latest news of this stock 

        Args:
            count: the number of news items to return

        Returns: 
            list of news(dict) items
        """
        pass


# TODO: Remove this when ready to submit project
def tester():
    """
    Quick example of how to use this class
    """

    stock = StockService("AAPL")
    history = stock.get_history(HistoryPeriod.DAYS_1)

    print(stock)

    # print("Data type")
    # print(type(history))

    # print("First five rows")
    # print(history.head())

    # print("Column names")
    # print(history.columns)

    # print("Number of rows")
    # print(len(history))

    # print("Latest available records")
    # print(history.tail(1))

    print("closing price column")
    print(f"latest close: {history["Close"].iloc[-1]:.2f}")


    print ("\nFull history print")
    print(history)


tester()