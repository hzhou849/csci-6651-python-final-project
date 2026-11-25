"""
Service layer for the portfolio app.

The Streamlit front end (or any other caller) should talk to the database
through these functions instead of touching the Django models directly.

Example:
    from polls.services import get_all_positions
    positions = get_all_positions(status="OPEN")
"""

from .account_service import create_account, deposit, get_all_accounts
from .position_service import get_all_positions
from .transaction_service import get_all_transactions

__all__ = [
    "create_account",
    "deposit",
    "get_all_accounts",
    "get_all_positions",
    "get_all_transactions",
]
