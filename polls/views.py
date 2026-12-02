from django.shortcuts import render

# Create your views here.

from django.http import HttpResponse


# Modules for yfinance and stock analyzer tools
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
from polls.models import Account, CTransaction, Position, Stock
from polls.services import * 
from controllers.yf_stock import *
from controllers.stock_analyzer import *
import time




def index(request):
    return HttpResponse("test")



def example(request):
    """
    Test view for development work
    Shows examples of how to create and account, buy stocks, and get the sector percentage breakdown of the portfolio.
    """

    # --- Creates the new account and buy ---
    #  account_id is an int
    # account_id = create_account("Main", initial_deposit=100000)["account_id"]
    #** TODO: will require a delay for the account created before you can call the stocks
    # time.sleep(2)
    account_id = 1 # or store the account_id created    



    # # # --- Buy Stocks --
    # buy_stock(account_id, "AMZN", 3, 150.13)
    # buy_stock(account_id, "NVDA", 10, 168.50)
    # buy_stock(account_id, "CHWY", 5, 168.50)
    # buy_stock(account_id, "DVN", 9, 168.50)
    # buy_stock(account_id, "CLF", 8, 168.50)
    # buy_stock(account_id, "AMD", 5, 168.50) 

    if account_id is None:
        return HttpResponse("Error creating account")

    curr_acct = 1 #  or store the account_id created

    # --- Get a list of all accounts ---
    # al = get_all_accounts()
    # print(f"All accounts: {al}")


    # --- Get all stocks held in account_id ---
    current_pos = get_all_positions(curr_acct)  
    print(f"current_pos: [{current_pos}]" )

    if not current_pos:                                                                                     
        return HttpResponse(f"No stocks held in account_id: {curr_acct}")                       

    # Create StockAnalyzer object to get access to functions
    sa = StockAnalyzer()             

    # Get the list of stocks to 
    for item in current_pos:
        print(f"{item["ticker_id"]}; {item["quantity"]}")

    sector_percent_list = sa.get_sector_percent(current_pos)

    for item in sector_percent_list:
        print(item)

    return HttpResponse(f"Sector percentage list:  <br>{ sector_percent_list}")

