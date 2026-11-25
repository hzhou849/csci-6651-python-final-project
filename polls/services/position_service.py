from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from polls.models import Account, CTransaction, Position

from .account_service import _account_to_dict, _to_money
from .stock_service import get_or_create_stock


def _position_to_dict(position):
    """Turn a Position row into a plain dict"""
    return {
        "position_id": position.position_id,
        "stock_id": position.stock_id_id,        # e.g. "NASDAQ:AMZN"
        "account_id": position.account_id_id,
        "side": position.side,
        "quantity": position.quantity,
        "entry_price": position.entry_price,
        "entry_time": position.entry_time,
        "square_off_price": position.square_off_price,
        "square_off_time": position.square_off_time,
        "status": position.status,
    }


def get_all_positions(status=None, account_id=None):
    """
    Return every position as a list of dicts, newest first.

    Args:
        status: optional, "OPEN" or "CLOSED" to only get those positions.
        account_id: optional, only get positions for this account.

    Raises:
        ValueError: if status is not "OPEN" or "CLOSED".
    """
    positions = Position.objects.all()

    if status is not None:
        status = status.upper()
        if status not in Position.Status.values:
            raise ValueError(
                f"status must be one of {Position.Status.values}, got {status!r}"
            )
        positions = positions.filter(status=status)

    if account_id is not None:
        positions = positions.filter(account_id=account_id)

    positions = positions.order_by("-entry_time", "-position_id")
    return [_position_to_dict(p) for p in positions]


def get_position(position_id):
    """Return one position as a dict, or None if it doesn't exist."""
    position = Position.objects.filter(position_id=position_id).first()
    return _position_to_dict(position) if position else None


def _to_quantity(value):
    """Convert value to a whole number of shares above 0, or raise ValueError."""
    try:
        quantity = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f"quantity must be a whole number, got {value!r}")
    if not quantity.is_finite() or quantity != quantity.to_integral_value() or quantity <= 0:
        raise ValueError(f"quantity must be a whole number above 0, got {value!r}")
    return int(quantity)


def _to_price(value):
    """Convert value to a price above 0 with max 2 decimals, or raise ValueError."""
    price = _to_money(value, "price")
    if price <= 0:
        raise ValueError(f"price must be more than 0, got {price}")
    return price


def _to_time(value, field_name):
    """Return value if it's a datetime, now if it's None, else raise ValueError."""
    if value is None:
        return timezone.now()
    if not isinstance(value, datetime):
        raise ValueError(f"{field_name} must be a datetime, got {value!r}")
    return value


def _change_cash(account_id, amount):
    """
    Add amount to the account's cash_balance (amount < 0 takes money out)
    and return the updated Account. Must be called inside transaction.atomic().

    Raises:
        ValueError: if the account doesn't exist, or taking money out would
            make the balance go below 0.
    """
    accounts = Account.objects.filter(account_id=account_id)
    if amount < 0:
        # Balance check and subtraction in one UPDATE, so two trades at the same
        # time can't both pass the check and overdraw the account.
        accounts = accounts.filter(cash_balance__gte=-amount)
    updated = accounts.update(cash_balance=F("cash_balance") + amount)

    if updated == 0:
        account = Account.objects.filter(account_id=account_id).first()
        if account is None:
            raise ValueError(f"account {account_id!r} not found")
        raise ValueError(
            f"insufficient funds: balance is {account.cash_balance}, cost is {-amount}"
        )
    return Account.objects.get(account_id=account_id)


def _open_position(side, account_id, stock_id, quantity, price, stock_name, entry_time):
    """Shared code for buy_stock and sell_stock."""
    quantity = _to_quantity(quantity)
    price = _to_price(price)
    entry_time = _to_time(entry_time, "entry_time")
    value = price * quantity  # price has max 2 decimals, so value does too

    if side == Position.Side.BUY:
        cash_change = -value  # buying costs money
        txn_type = CTransaction.Transaction_Type.BUY
    else:
        cash_change = value   # short selling pays out the sale money
        txn_type = CTransaction.Transaction_Type.SELL

    with transaction.atomic():
        stock = get_or_create_stock(stock_id, stock_name)
        account = _change_cash(account_id, cash_change)
        position = Position.objects.create(
            stock_id_id=stock["stock_id"],
            account_id=account,
            side=side,
            quantity=quantity,
            entry_price=price,
            entry_time=entry_time,
        )
        CTransaction.objects.create(
            account_id=account,
            position_id=position,
            txn_type=txn_type,
            amount=cash_change,
        )

    return {"position": _position_to_dict(position), "account": _account_to_dict(account)}


def buy_stock(account_id, stock_id, quantity, price, stock_name=None, entry_time=None):
    """
    Buy shares of a stock and open a new BUY (long) position.

    You make money if the price goes UP before you square off.

    In one database transaction (all or nothing) this:
      1. adds the stock to the Stock table if it isn't there yet,
      2. checks the account has enough cash and takes the cost out,
      3. saves an OPEN position with side BUY,
      4. saves a BUY cash transaction with amount = -(quantity x price).

    Args:
        account_id: id of the account that is buying.
        stock_id: "EXCHANGE:TICKER", e.g. "NASDAQ:AMZN" (case doesn't matter).
        quantity: whole number of shares above 0.
        price: price per share above 0, max 2 decimal places.
        stock_name: optional, saved only if the stock is new (defaults to the ticker).
        entry_time: optional datetime of the buy, defaults to now.

    Returns:
        {"position": <position dict>, "account": <updated account dict>}

    Raises:
        ValueError: if an input is invalid, the account doesn't exist, or the
            account doesn't have enough cash (nothing is saved).
    """
    return _open_position(
        Position.Side.BUY, account_id, stock_id, quantity, price, stock_name, entry_time
    )


def sell_stock(account_id, stock_id, quantity, price, stock_name=None, entry_time=None):
    """
    Short sell shares of a stock and open a new SELL (short) position.

    You make money if the price goes DOWN before you square off. This is NOT
    how you close a position you bought: use square_off_position for that.

    In one database transaction (all or nothing) this:
      1. adds the stock to the Stock table if it isn't there yet,
      2. adds the sale money to the account's cash,
      3. saves an OPEN position with side SELL,
      4. saves a SELL cash transaction with amount = +(quantity x price).

    Args and Returns: same as buy_stock.

    Raises:
        ValueError: if an input is invalid or the account doesn't exist
            (nothing is saved).
    """
    return _open_position(
        Position.Side.SELL, account_id, stock_id, quantity, price, stock_name, entry_time
    )


def square_off_position(position_id, price, square_off_time=None):
    """
    Close an OPEN position at the given price.

    - BUY position:  sells the shares, cash goes UP by quantity x price
                     (SELL cash transaction, positive amount).
    - SELL position: buys the shares back, cash goes DOWN by quantity x price
                     (BUY cash transaction, negative amount).

    In one database transaction (all or nothing) this marks the position
    CLOSED with square_off_price / square_off_time, saves the cash
    transaction, and updates cash_balance.

    Args:
        position_id: id of the position to close.
        price: current price per share above 0, max 2 decimal places.
        square_off_time: optional datetime, defaults to now. Can't be before
            the position's entry_time.

    Returns:
        {
            "position": <closed position dict>,
            "account": <updated account dict>,
            "realized_pnl": profit (+) or loss (-) as a Decimal,
        }

    Raises:
        ValueError: if an input is invalid, the position doesn't exist or is
            already closed, or (for a SELL position) the account doesn't have
            enough cash to buy the shares back (nothing is saved).
    """
    price = _to_price(price)
    square_off_time = _to_time(square_off_time, "square_off_time")

    with transaction.atomic():
        position = Position.objects.filter(position_id=position_id).first()
        if position is None:
            raise ValueError(f"position {position_id!r} not found")
        if position.account_id_id is None:
            raise ValueError(f"position {position_id!r} has no account")
        if square_off_time < position.entry_time:
            raise ValueError("square_off_time can't be before the position's entry_time")

        # Only close it if it's still OPEN, checked in the same UPDATE, so the
        # same position can't be squared off twice at the same time.
        closed = Position.objects.filter(
            position_id=position_id, status=Position.Status.OPEN
        ).update(
            status=Position.Status.CLOSED,
            square_off_price=price,
            square_off_time=square_off_time,
        )
        if closed == 0:
            raise ValueError(f"position {position_id!r} is already closed")

        value = price * position.quantity
        if position.side == Position.Side.BUY:
            cash_change = value   # selling the shares we own pays us
            txn_type = CTransaction.Transaction_Type.SELL
            realized_pnl = (price - position.entry_price) * position.quantity
        else:
            cash_change = -value  # buying the shorted shares back costs us
            txn_type = CTransaction.Transaction_Type.BUY
            realized_pnl = (position.entry_price - price) * position.quantity

        account = _change_cash(position.account_id_id, cash_change)
        CTransaction.objects.create(
            account_id=account,
            position_id=position,
            txn_type=txn_type,
            amount=cash_change,
        )
        position.refresh_from_db()

    return {
        "position": _position_to_dict(position),
        "account": _account_to_dict(account),
        "realized_pnl": realized_pnl,
    }
