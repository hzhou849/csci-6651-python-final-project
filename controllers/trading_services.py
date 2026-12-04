"""
Transactions wrapper class to help the GUI and invokes 
"""

from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
from polls.models import Account, CTransaction, Position, Stock
from polls.services import * 
from controllers.yf_stock import *
from controllers.stock_analyzer import *
import time
import re

# Exception handling
from config.exceptions import TradeError, AccountInfoError

from config.logger import get_logger

logger = get_logger(__name__)

    
class TradingServices():
    """
    Trading services for the GUI front end
    """

    def _validate_account(account_id: int):
        if account_id is None or account_id <= 0:
            raise AccountInfoError("Invalid or missing account id")

    def _validate_ticker(ticker: str):
        """
        Helper function to validate ticker symbol
        """
        cleaned_ticker = ticker.strip().upper()
        if not re.fullmatch( r"[A-Z0-9^][A-Z0-9.-]{0,19}", ticker):
            raise InvalidTickerError("Invalid ticker symbol format")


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


    def deposit(self, account_id:int, amount:float) -> dict[str, any]:
        """
        deposit cash into account_id

        Returns: 
             Account dictionary
        """

        self._validate_account(account_id)

        return deposit( account_id, amount )


    def buy(self, account_id:int , ticker:str, quantity:int) -> dict[str, any]:
        """

        Returns:
            Position list 
        """
        
        self._validate_account(account_id)
        self._validate_ticker(ticker)
    
        # Get the latest price from yfinance
        # USE yfinace calls?
        stock = yf.Ticker(ticker)
        current_price = round(ticker.fast_info.last_price,2)

        if current_price < 0 and not isinstance(int, float):
            raise TradeError(f"invalid price for stock ticker: {ticker}; val:{current_price}")

        buy_stock(account_id, ticker, quantity, current_price )


    
    def get_account_positions(self, account_id) -> dict[str, any]:
        """
        Returns: All stocks held by the current account_id [ticker_id, quantity]
        """

        self._validate_account(account_id)
        return get_all_positions(account_id)




    

    
        