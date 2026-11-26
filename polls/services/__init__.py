"""
Service layer for the portfolio app.

The Streamlit front end (or any other caller) should talk to the database
through these functions instead of touching the Django models directly.

Example:
    from polls.services import get_all_positions
    positions = get_all_positions(status="OPEN")
"""

from .account_service import (
    create_account,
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
    square_off_position,
)
from .stock_service import get_all_stocks, get_or_create_stock, get_stock
from .transaction_service import get_all_transactions, get_transaction

__all__ = [
    "buy_stock",
    "create_account",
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
    "square_off_position",
    "withdraw",
]
