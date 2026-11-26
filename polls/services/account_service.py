from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F

from polls.models import Account, CTransaction, Position


def _account_to_dict(account):
    """Turn an Account row into a plain dict"""
    return {
        "account_id": account.account_id,
        "account_name": account.account_name,
        "currency": account.currency,
        "created_at": account.created_at,
        "cash_balance": account.cash_balance,
    }


def _to_money(value, field_name):
    """
    Convert value (number or string) to a Decimal with at most 2 decimal places.

    Raises:
        ValueError: if value is not a finite number or has more than 2 decimals.
    """
    try:
        # str() first so a float like 0.1 doesn't turn into 0.1000000000000000055...
        amount = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f"{field_name} must be a number, got {value!r}")
    if not amount.is_finite():
        raise ValueError(f"{field_name} must be a number, got {value!r}")
    if amount != amount.quantize(Decimal("0.01")):
        raise ValueError(f"{field_name} can have at most 2 decimal places")
    return amount


def get_all_accounts():
    """Return every account as a list of dicts, oldest first."""
    accounts = Account.objects.order_by("created_at", "account_id")
    return [_account_to_dict(a) for a in accounts]


def get_account(account_id):
    """Return one account as a dict, or None if it doesn't exist."""
    account = Account.objects.filter(account_id=account_id).first()
    return _account_to_dict(account) if account else None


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

    initial_deposit = _to_money(initial_deposit, "initial_deposit")
    if initial_deposit < 0:
        raise ValueError("initial_deposit must be 0 or more")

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


def deposit(account_id, amount):
    """
    Add money to an account and return the updated account as a dict.

    Saves a DEPOSIT cash transaction and increases cash_balance by the same
    amount, together in one database transaction (all or nothing).

    Args:
        account_id: id of the account to add money to.
        amount: money to add (> 0, max 2 decimal places), number or string.

    Raises:
        ValueError: if the amount is invalid or the account doesn't exist
            (nothing is saved).
    """
    amount = _to_money(amount, "amount")
    if amount <= 0:
        raise ValueError("amount must be more than 0")

    with transaction.atomic():
        # F() makes the database do "cash_balance = cash_balance + amount" itself,
        # so two deposits at the same time can't overwrite each other.
        updated = Account.objects.filter(account_id=account_id).update(
            cash_balance=F("cash_balance") + amount
        )
        if updated == 0:
            raise ValueError(f"account {account_id!r} not found")

        account = Account.objects.get(account_id=account_id)
        CTransaction.objects.create(
            account_id=account,
            txn_type=CTransaction.Transaction_Type.DEPOSIT,
            amount=amount,
        )

    return _account_to_dict(account)


def withdraw(account_id, amount):
    """
    Take money out of an account and return the updated account as a dict.

    Saves a WITHDRAW cash transaction (with a negative amount) and lowers
    cash_balance by the same amount, together in one database transaction
    (all or nothing).

    Args:
        account_id: id of the account to take money from.
        amount: money to take out (> 0, max 2 decimal places), number or string.

    Raises:
        ValueError: if the amount is invalid, the account doesn't exist, or the
            account doesn't have enough cash (nothing is saved).
    """
    amount = _to_money(amount, "amount")
    if amount <= 0:
        raise ValueError("amount must be more than 0")

    with transaction.atomic():
        # The balance check is part of the UPDATE itself, so two withdrawals at
        # the same time can't both pass the check and overdraw the account.
        updated = Account.objects.filter(
            account_id=account_id, cash_balance__gte=amount
        ).update(cash_balance=F("cash_balance") - amount)

        if updated == 0:
            account = Account.objects.filter(account_id=account_id).first()
            if account is None:
                raise ValueError(f"account {account_id!r} not found")
            raise ValueError(
                f"insufficient funds: balance is {account.cash_balance}, tried to withdraw {amount}"
            )

        account = Account.objects.get(account_id=account_id)
        CTransaction.objects.create(
            account_id=account,
            txn_type=CTransaction.Transaction_Type.WITHDRAW,
            amount=-amount,  # money out is negative
        )

    return _account_to_dict(account)


def delete_account(account_id):
    """
    Permanently delete an account together with all of its positions and
    cash transactions, so nothing is left pointing at a missing account.

    The account must have no OPEN positions: square them off first.
    Any remaining cash_balance is deleted with the account.

    Everything happens in one database transaction (all or nothing).

    Args:
        account_id: id of the account to delete.

    Returns:
        {
            "account": <dict of the account as it was before deleting>,
            "deleted_positions": number of positions deleted,
            "deleted_transactions": number of cash transactions deleted,
        }

    Raises:
        ValueError: if the account doesn't exist or still has OPEN positions
            (nothing is deleted).
    """
    with transaction.atomic():
        account = Account.objects.filter(account_id=account_id).first()
        if account is None:
            raise ValueError(f"account {account_id!r} not found")

        positions = Position.objects.filter(account_id=account_id)
        open_count = positions.filter(status=Position.Status.OPEN).count()
        if open_count:
            raise ValueError(
                f"account {account_id!r} still has {open_count} OPEN position(s), "
                "square them off first"
            )

        account_dict = _account_to_dict(account)
        # Transactions first: they point at both the account and its positions.
        deleted_transactions, _ = CTransaction.objects.filter(account_id=account_id).delete()
        deleted_positions, _ = positions.delete()
        account.delete()

    return {
        "account": account_dict,
        "deleted_positions": deleted_positions,
        "deleted_transactions": deleted_transactions,
    }
