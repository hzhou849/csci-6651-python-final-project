from decimal import Decimal, InvalidOperation

from django.db import transaction

from polls.models import Account, CTransaction


def _account_to_dict(account):
    """Turn an Account row into a plain dict (easy to use with pandas / Streamlit)."""
    return {
        "account_id": account.account_id,
        "account_name": account.account_name,
        "currency": account.currency,
        "created_at": account.created_at,
        "cash_balance": account.cash_balance,
    }


def get_all_accounts():
    """Return every account as a list of dicts, oldest first."""
    accounts = Account.objects.order_by("created_at", "account_id")
    return [_account_to_dict(a) for a in accounts]


def create_account(account_name, currency, initial_deposit=0):
    """
    Create a new account and return it as a dict.

    Args:
        account_name: e.g. "Main Brokerage" (1-100 characters).
        currency: 3-letter code, e.g. "USD" (case doesn't matter).
        initial_deposit: optional starting cash (>= 0, max 2 decimal places).
            If above 0, a DEPOSIT cash transaction is saved too, so
            cash_balance always equals the sum of the account's transactions.

    Raises:
        ValueError: if any of the inputs are invalid (nothing is saved).
    """
    account_name = (account_name or "").strip()
    if not account_name:
        raise ValueError("account_name is required")
    if len(account_name) > 100:
        raise ValueError("account_name must be at most 100 characters")

    currency = (currency or "").strip().upper()
    if len(currency) != 3 or not currency.isalpha():
        raise ValueError(f"currency must be a 3-letter code like 'USD', got {currency!r}")

    try:
        # str() first so a float like 0.1 doesn't turn into 0.1000000000000000055...
        initial_deposit = Decimal(str(initial_deposit))
    except InvalidOperation:
        raise ValueError(f"initial_deposit must be a number, got {initial_deposit!r}")
    if not initial_deposit.is_finite() or initial_deposit < 0:
        raise ValueError("initial_deposit must be 0 or more")
    if initial_deposit != initial_deposit.quantize(Decimal("0.01")):
        raise ValueError("initial_deposit can have at most 2 decimal places")

    # All or nothing: either the account and its deposit are both saved, or neither.
    with transaction.atomic():
        account = Account.objects.create(
            account_name=account_name,
            currency=currency,
            cash_balance=initial_deposit,
        )
        if initial_deposit > 0:
            CTransaction.objects.create(
                account_id=account,
                txn_type=CTransaction.Transaction_Type.DEPOSIT,
                amount=initial_deposit,
            )

    return _account_to_dict(account)
