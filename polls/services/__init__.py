"""
Service layer for the portfolio app.

The Streamlit front end (or any other caller) should talk to the database
through these functions instead of touching the Django models directly.

Example:
    from polls.services import buy_stock, get_position
    buy_stock(account_id=1, ticker_id="AMZN", quantity=10, price=150)
    get_position(1, "AMZN")   # what account 1 holds of AMZN
"""

from .account_service import (
    create_account,
    create_user_account,
    delete_account,
    deposit,
    get_account,
    get_all_accounts,
    withdraw,
)
from .position_service import (
    buy_stock,
    get_all_positions,
    get_position,
    get_realized_pnl,
    get_realized_pnl_by_period,
    sell_stock,
)
from .stock_service import get_all_stocks, get_or_create_stock, get_stock
from .transaction_service import get_all_transactions, get_transaction

__all__ = [
    "buy_stock",
    "create_account",
    "create_user_account",
    "delete_account",
    "deposit",
    "get_account",
    "get_all_accounts",
    "get_all_positions",
    "get_all_stocks",
    "get_all_transactions",
    "get_or_create_stock",
    "get_position",
    "get_realized_pnl",
    "get_realized_pnl_by_period",
    "get_stock",
    "get_transaction",
    "sell_stock",
    "withdraw",
]
