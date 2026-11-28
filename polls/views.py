from django.shortcuts import render, redirect
from django.http import HttpResponse
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User


# Modules for yfinance and stock analyzer tools
from polls.services import get_all_accounts
from controllers.trading_services import TradingServices
from config.logger import get_logger


# Get a logger instance for debugging
logger = get_logger(__name__)

def index(request):
    if request.user.is_authenticated:
        return redirect('dashboard')  # Redirect to the dashboard if the user is already logged in
    
    if request.method == 'POST':
        # Handle the form submission here
        username = request.POST.get('username')
        password = request.POST.get('password')

        # You can add your logic to authenticate the user here
        user = authenticate(username=username, password=password)
        if user is not None:
            # A backend authenticated the credentials
            login(request, user)
            return redirect('dashboard')  # Redirect to the dashboard page after successful login

    data = {
        'title': 'Login'
    }

    return render(request, 'index.html', data)


def signup(request):
    if request.user.is_authenticated:
        return redirect('dashboard')  # Redirect to the dashboard if the user is already logged in
    
    if request.method == 'POST':
        # Handle the form submission here
        username = request.POST.get('username')
        password = request.POST.get('password')
        email = request.POST.get('email')
        confirm_password = request.POST.get('confirm')

        # You can add your logic to create a new user here
        if password == confirm_password:
            User.objects.create_user(username=username, email=email, password=password)
            return redirect('index')  # Redirect to the login page after successful signup

    data = {
        'title': 'Sign Up'
    }

    return render(request, 'signup.html', data)


def logout_view(request):
    # Log out the user
    logout(request)
    return redirect('index')  # Redirect to the login page after logout


@login_required(login_url="/")
def dashboard(request):


    data = {
        'title': 'Dashboard'
    }

    return render(request, 'dashboard.html', data)


@login_required(login_url="/")
def diversity(request):


    data = {
        'title': 'Diversity'
    }

    return render(request, 'diversity.html', data)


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

    # --- Check current positions after purchasing stocks ---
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

