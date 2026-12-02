from django.shortcuts import render

# Create your views here.
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
from polls.models import Account, CTransaction, Position, Stock
from polls.services import * 
from controllers.stocks import *
from controllers.stock_analyzer import *

from django.http import HttpResponse


def index(request):
    # print("*** RUnning test view ***")
    return HttpResponse("test")


def transactions(request):
    """
    Test view for development work
    """
    # stock_list = ["NVDA", "AAPL", "CHWY", "DVN", "CLF", "AMD"]

    # Creates the new account and buy
    # account_id = create_account("Main", initial_deposit=100000)["account_id"]
    # buy_stock(curr_acct, "AMZN", 3, 150.13)
    # buy_stock(curr_acct, "NVDA", 10, 168.50)
    # buy_stock(curr_acct, "CHWY", 5, 168.50)
    # buy_stock(curr_acct, "DVN", 9, 168.50)
    # buy_stock(curr_acct, "CLF", 8, 168.50)
    # buy_stock(curr_acct, "AMD", 5, 168.50)


    curr_acct = 1
    # al = get_all_accounts()

    current_pos = get_all_positions(curr_acct)
    sa = StockAnalyzer()


    print(f"*** Testing transactions*** ")

    # for item in current_pos:
    #     for k,v in item.items():
    #         print(f"{k} : {v}")
    #     print("\n")               

    # Get the list of stocks to 
    for item in current_pos:
        print(f"{item["ticker_id"]}; {item["quantity"]}")

    sector_percent_list = sa.get_sector_percent(current_pos)

    for item in sector_percent_list:
        print(item)

    # return HttpResponse("Working8***")
    return HttpResponse(f"Result { curr_acct}<br> { current_pos}")




