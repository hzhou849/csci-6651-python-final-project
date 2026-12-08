from collections import Counter
from wsgiref import validate

from django.shortcuts import render, redirect
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
import re
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User


# Modules for yfinance and stock analyzer tools
from polls.services import create_user_account, get_all_accounts, get_account
from controllers.trading_services import TradingServices
from controllers.yf_stock import HistoryPeriod, YfStock
from config.logger import get_logger
from config.helpers import validate_ticker



# Get a logger instance for debugging
logger = get_logger(__name__)

def index(request):
    if request.user.is_authenticated:
        return redirect('/dashboard/')  # Redirect to the dashboard if the user is already logged in
    
    if request.method == 'POST':
        # Handle the form submission here
        username = request.POST.get('username')
        password = request.POST.get('password')

        # You can add your logic to authenticate the user here
        user = authenticate(username=username, password=password)
        if user is not None:
            # A backend authenticated the credentials
            login(request, user)
            response = redirect('/dashboard/')
            response.set_cookie('sau_id', request.user.id)

            return response  # Redirect to the dashboard page after successful login

    data = {
        'title': 'Login'
    }

    return render(request, 'index.html', data)


def signup(request):
    if request.user.is_authenticated:
        return redirect('/dashboard/')  # Redirect to the dashboard if the user is already logged in
    
    if request.method == 'POST':
        # Handle the form submission here
        username = request.POST.get('username').strip()
        password = request.POST.get('password').strip()
        email = request.POST.get('email').strip()
        confirm_password = request.POST.get('confirm').strip()

        # You can add your logic to create a new user here
        if password == confirm_password:
            create_user_account(username, email, password)
            return redirect('/')  # Redirect to the login page after successful signup

    data = {
        'title': 'Sign Up'
    }

    return render(request, 'signup.html', data)


def logout_view(request):
    # Log out the user
    logout(request)
    response = redirect('/')
    response.delete_cookie('sau_id')

    return response  # Redirect to the login page after logout


@login_required(login_url="/")
def dashboard(request):
    ts = TradingServices()
    positions = ts.get_account_positions(account_id=request.user.id)
    invested_balance = 0

    holdings = []
    for position in positions:
        ticker = position["ticker_id"]
        try:
            current_price = float(ts.get_current_price(ticker) or 0.0)
        except Exception:
            current_price = float(position["average_price"])
        total_value = current_price * position["quantity"]
        holdings.append({
            "symbol": ticker,
            "shares": position["quantity"],
            "price": f"{current_price:.2f}",
            "total_value": f"{total_value:.2f}",
        })
        invested_balance += total_value

    buying_power = ts.get_account_info(request.user.id)["cash_balance"]

    data = {
        'title': 'Dashboard',
        "holdings": holdings,
        "buying_power": buying_power,
        "invested_balance": invested_balance,
        "articles": YfStock("NVDA").get_latest_news(6),
    }

    return render(request, 'dashboard.html', data)


def cash_from_dashboard(request, action):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)

    amount = request.POST.get("amount", "")
    try:
        result = getattr(TradingServices(), action)(request.user.id, amount)
    except ValueError as err:
        return JsonResponse({"error": str(err)}, status=400)
    return JsonResponse({"cash_balance": result["cash_balance"]}, safe=False)


@login_required(login_url="/")
def deposit_view(request):
    return cash_from_dashboard(request, "deposit")


@login_required(login_url="/")
def withdraw_view(request):
    return cash_from_dashboard(request, "withdraw")


def get_dashboard_chart(request, user_id):
    ts = TradingServices()
    series_list = ts.get_portfolio_history(request.user.id, request.GET.get("period", "5d"))
    quantities = {p["ticker_id"]: p["quantity"] for p in ts.get_account_positions(request.user.id)}

    # Counter adds values that share a date label, so each date's total is the sum across holdings.
    # Each close is multiplied by the number of shares held of that ticker.
    totals = Counter()
    for series in series_list:
        shares = quantities.get(series["id"], 0)
        for point in series["values"]:
            totals[point["label"]] += point["value"] * shares

    values = [{"label": label, "value": round(totals[label], 2)} for label in sorted(totals)]
    return JsonResponse([{"id": "portfolio", "values": values}], safe=False)


@login_required(login_url="/")
def diversity(request):

    data = {
        "title": "Diversity",
    }
    return render(request, "diversity.html", data)


def get_diversity_chart(request, user_id):
    ts = TradingServices()
    current_pos = ts.get_account_positions(user_id)
    stock_list = [{"ticker_id": pos["ticker_id"], "total_cost": pos["total_cost"]} for pos in current_pos]

    sector_percent_list = ts.get_sector_percent(stock_list)

    # One pie slice per sector: {id, value} where value is the sector's percent of the portfolio
    slices = [
        {"id": sector, "value": percent}
        for item in sector_percent_list
        for sector, percent in item.items()
    ]
    return JsonResponse(slices, safe=False)


@login_required(login_url="/")
def stock(request, ticker):
    ts = TradingServices()
    try:
        stock = ts.get_stock(request.user.id, ticker)
    except:
        return redirect('/dashboard/')
    key_stats = ts.get_key_stats(ticker)
    news = ts.get_news(ticker, 3)

    data = {
        "title": f"Stock: {ticker}",
        "ticker": ticker,
        "account_id": request.user.id,
        "stock": stock,
        "key_stats": key_stats,
        "news":news
    }

    return render(request, "stock.html", data)


def search_stock(request):
    return JsonResponse({"Results": validate_ticker(request.GET.get("ticker", "").strip().upper())})
    
    
def get_stock_chart(request, ticker):
    try:
        period = HistoryPeriod(request.GET.get("period", HistoryPeriod.MONTH_1))
    except ValueError:
        return HttpResponseBadRequest(f"period must be one of {[p.value for p in HistoryPeriod]}")
    return JsonResponse(TradingServices().get_price_history(ticker, period), safe=False)


def get_stock_price(request, ticker):
    return JsonResponse({"price": TradingServices().get_current_price(ticker)})


def trade_from_stock_page(request, ticker, action):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)

    account_id = int(request.POST["account_id"])
    quantity = int(request.POST["quantity"])
    # getattr looks up the method named by action ("buy" or "sell") on the service
    result = getattr(TradingServices(), action)(account_id, ticker, quantity)
    return JsonResponse({"result": result}, safe=False)


def buy_stock(request, ticker):
    return trade_from_stock_page(request, ticker, "buy")


def sell_stock(request, ticker):
    return trade_from_stock_page(request, ticker, "sell")


def ex_trade_service(request):
    """
    Test TradServices class

    """
    exist= False
    account_id = -1
    ts = TradingServices()


    #  --- Checks for existing account Creates the new account and buy ---
    all_acct = get_all_accounts()
    logger.info(all_acct)

    
    # Check for existing account before creating a new one
    for item in all_acct:
        curr_acct_name = item["account_name"]
        print(item["account_name"])
        if curr_acct_name == "broker":
            exist = True
            account_id = item["account_id"]
            break
    if exist:  
        logger.info(f"Account 'broker' already exists. ACCOUNT_ID:{account_id}: {curr_acct_name}")
        pass
    else: # Account does not exist
        account_id  = ts.create_account("broker", 100000)
        logger.info(f"New Account created! account_id: {account_id}")


    # --- Deposit money into account and check status ---
    status = ts.get_account_info(account_id)
    logger.info(f"account balalnce: {status["cash_balance"]}")
    new_money  = ts.deposit(account_id, 10000.88)
    logger.info(f"balance after deposit: {new_money}")


    # --- Withdraw money into account and re-check the status ---
    status = ts.get_account_info(account_id)
    logger.info(f"account balalnce: {status["cash_balance"]}")
    new_money  = ts.withdraw(account_id, 300)
    logger.info(f"balance after withdraw: {new_money}")

    ts.get_account_info(account_id)

    # --- Buy Stocks, the function will auto retrieve current price --
    ts.buy(account_id, "AMZN", 3)
    ts.buy(account_id, "NVDA", 10)
    ts.buy(account_id, "CHWY", 5)
    ts.buy(account_id, "DVN", 9)
    ts.buy(account_id, "CLF", 8)
    ts.buy(account_id, "AMD", 5) 

    # --- Check current positions after purchasing stocks ---a
    current_pos = ts.get_account_positions(account_id)
    for item in current_pos:
        logger.info(item)


    # --- Sell Stocks ---
    # ts.sell(account_id, "AMZN", 1)
    # ts.sell(account_id, "NVDA", 1)

    # Recheck current position after selling the stocks
    current_pos = ts.get_account_positions(account_id)
    for item in current_pos:
        logger.info(f"{item["ticker_id"]}; {item["quantity"]}")


    # --- Get the sector percentage list ---
    sector_percent_list = ts.get_sector_percent(current_pos)
    for item in sector_percent_list:
            print(item)



    return HttpResponse(f"account_id: {account_id} <br> {current_pos}")

