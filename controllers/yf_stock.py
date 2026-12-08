"""
yFinance service interface class


file: stocks.py

Stock service class to retrive stock information form yFinance


__all__ = ['Stock', 'HistoryPeriod', 'StockServiceError', 'InvalidTickerError', 'StockDataError']
"""


import re
import yfinance as yf
import pandas as pd
from enum import Enum, StrEnum
from config.exceptions import TradeError, InvalidTickerError, YfStockDataError
from config.helpers import validate_ticker
from config.logger import get_logger

logger = get_logger(__name__)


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
class YfStock:
    """
    Stock service interface class to retrieve stock data from yFinance

    Args:
        ticker - stock ticker symbol to inquiry.
    """

    def __init__(self, ticker:str):

        self.ticker = ticker.strip().upper()

        # if not re.fullmatch( r"[A-Z0-9^][A-Z0-9.-]{0,19}", self.ticker):
        #     raise InvalidTickerError("Invalid ticker symbol format")
        validate_ticker(ticker)

        self.stock = yf.Ticker(self.ticker)

    @staticmethod
    def get_current_price(self, ticker:str) -> float:
        """
        Get this instance's current stock price
        """
        validate_ticker(ticker)
        return round(self.stock.fast_info.last_price,2)
    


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
            raise YfStockDataError(f"Failed to retrieve data for : {self.ticker}") from err

        if history.empty:
            raise YfStockDataError(f"No valid data available for: {self.ticker}")

        # history = history.copy

        history = history.dropna( subset=["Open", "High", "Low", "Close"])
        
        return history


    def get_company_info(self) -> dict:
        """
        Gets the company infomration 

        Returns:
            dict{} with ticker, name, sector, industry, market_cap, description
        """

        info = self.stock.get_info()

        return {
            "ticker": self.ticker,
            "name": info.get("longName") or info.get("shortName") or self.ticker,
        }

    def key_statistics(self) -> dict:
        """
        Retrieves keys stats for the stock
        Market cap, Day-high, 52 week high, P/E Ratio, dividend yield, open_price, avg volume, volume
        
        Returns:
            dict with key stats
        """

        info = self.stock.get_info()
        logger.info(f"{info.get("marketCap")}")
        

        return {
            "marketCap" : str(f"${info.get("marketCap"):,.0f}"),
            "peRatio" : round(info.get("trailingPE"), 2),
            "dividendYield": info.get("dividendYield"), 
            "averageVolume": info.get("averageVolume"),
            "highToday": info.get("dayHigh"),
            "lowToday" : info.get("dayLow"),
            "OpenPrice": info.get("open"),
            "volume" : info.get("volume"),
            "52High" : round(self.stock.fast_info.get("yearHigh"),2),
            "52Low" : round(self.stock.fast_info.get("yearLow"),2)
        }



    def get_latest_news(self, count:int) ->list[dict[str, any]]:
        """
        Retrieves the latest news of this stock.
        Add /remove from the desired fields as needed

        Args:
            count: the number of news items to return

        Returns: 
            list of news(dict) items
        """
        desired_fields = {"id",  "title", "summary", "pubDate", "thumbnail"}

        filtered_news = []
        for item in self.stock.get_news(count):
            temp_item={}
            for d_key in desired_fields:
                if d_key in item["content"]:
                    # adds dict key  = value of d_key
                    temp_item[d_key] = item["content"][d_key]
            filtered_news.append(temp_item)
        
        # filtered_news=[ 
        #   { key : item["content"][key] for key in desired_fields if key in item["content"]} 
        #   for item in self.stock.get_news(count) 
        # ]

        return filtered_news    


    def get_sector(ticker:str) -> str:
        """
        Get the sector of specified stock ticker

        Args: 
            ticker: Ticker symbol of stock 

        Returns: 
            String of sector for this stock
        """

        return yf.Ticker(ticker).info.get("sector")




# TODO: Remove this when ready to submit project
def tester():
    """
    Quick example of how to use this class
    """

    stock = YfStock("NVDA")
    history = stock.get_history(HistoryPeriod.DAYS_1)

    print(stock)

    print("Data type")
    print(type(history))

    print("First five rows")
    print(history.head())

    print("Column names")
    print(history.columns)

    print("Number of rows")
    print(len(history))

    print("Latest available records")
    print(history.tail(1))

    print("closing price column")
    print(f"latest close: {history["Close"].iloc[-1]:.2f}")


    print ("\nFull history print")
    print(history)

    filtered = stock.get_latest_news(3)
    print(filtered)                                                                                                                                                                                                     

    print("Test latest news:\n")
    for item in filtered:
        print("\n\n***************************************************************************************" )
        for key, value in item.items():
            print(f"{key} : {value}\n")


    print(f"Latest price: {stock.get_current_price()}")
    print(f"Get company info: {stock.get_company_info()}")
    print(f"get key statistics: {stock.key_statistics()}")

 

# Test driver
# tester()
