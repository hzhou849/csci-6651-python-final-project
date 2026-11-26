import calendar
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from polls.models import Account, CTransaction, Position

from .account_service import _account_to_dict, _to_money
from .stock_service import _parse_stock_id, get_or_create_stock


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


def get_all_positions(status=None, account_id=None, stock_id=None):
    """
    Return every position as a list of dicts, newest first.

    Args:
        status: optional, "OPEN" or "CLOSED" to only get those positions.
        account_id: optional, only get positions for this account.
        stock_id: optional, "EXCHANGE:TICKER" (e.g. "NASDAQ:AMZN", case
            doesn't matter) to only get positions in that stock.

    Raises:
        ValueError: if status is not "OPEN" or "CLOSED", or stock_id is not
            in EXCHANGE:TICKER form.
    """
    positions = Position.objects.all()

    if stock_id is not None:
        stock_id, _, _ = _parse_stock_id(stock_id)
        positions = positions.filter(stock_id=stock_id)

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


def _pnl(side, entry_price, square_off_price, quantity):
    """Profit (+) or loss (-): BUY gains when the price rises, SELL when it falls."""
    if side == Position.Side.BUY:
        return (square_off_price - entry_price) * quantity
    return (entry_price - square_off_price) * quantity


def _closed_positions(account_id):
    """CLOSED positions of an account, or ValueError if the account doesn't exist."""
    if not Account.objects.filter(account_id=account_id).exists():
        raise ValueError(f"account {account_id!r} not found")
    return Position.objects.filter(account_id=account_id, status=Position.Status.CLOSED)


def _sum_pnl(rows):
    """Add up (side, entry_price, square_off_price, quantity) rows to a 2-decimal total."""
    # Added up in Python with Decimal (not in SQL) so the total is exact.
    total = sum((_pnl(*row) for row in rows), Decimal("0.00"))
    return total.quantize(Decimal("0.01"))


def get_realized_pnl(account_id, since=None, until=None):
    """
    Return the account's total profit (+) or loss (-) from CLOSED positions,
    as a Decimal. OPEN positions are not counted (they have no square-off
    price yet). Returns Decimal("0.00") if nothing has been closed.

    Args:
        account_id: id of the account.
        since: optional datetime, only count positions squared off at or after it.
        until: optional datetime, only count positions squared off at or before it.

    Raises:
        ValueError: if the account doesn't exist, or since/until is not a datetime.
    """
    positions = _closed_positions(account_id)
    for name, value in (("since", since), ("until", until)):
        if value is not None and not isinstance(value, datetime):
            raise ValueError(f"{name} must be a datetime, got {value!r}")
    if since is not None:
        positions = positions.filter(square_off_time__gte=since)
    if until is not None:
        positions = positions.filter(square_off_time__lte=until)

    return _sum_pnl(
        positions.values_list("side", "entry_price", "square_off_price", "quantity")
    )


def _months_ago(moment, months):
    """Same day and time `months` months before `moment` (day clamped, e.g. May 31 -> Feb 28)."""
    month_index = moment.year * 12 + (moment.month - 1) - months
    year, month = divmod(month_index, 12)
    month += 1
    days_in_month = [31, 29 if calendar.isleap(year) else 28, 31, 30, 31, 30,
                     31, 31, 30, 31, 30, 31][month - 1]
    return moment.replace(year=year, month=month, day=min(moment.day, days_in_month))


# label -> number of months back (None = special case)
_PNL_PERIODS = {
    "1M": 1,
    "3M": 3,
    "6M": 6,
    "1Y": 12,
    "YTD": None,  # since Jan 1 of this year
    "ALL": None,  # everything
}


def get_realized_pnl_by_period(account_id, now=None):
    """
    Return the account's realized profit (+) or loss (-) for common periods,
    based on when each position was squared off:

        {
            "1M":  last 1 month,
            "3M":  last 3 months,
            "6M":  last 6 months,
            "1Y":  last 12 months,
            "YTD": since Jan 1 of this year,
            "ALL": all time,
        }

    Each value is a Decimal with 2 decimals. Only one database query is made.

    Args:
        account_id: id of the account.
        now: optional datetime to count back from, defaults to now.

    Raises:
        ValueError: if the account doesn't exist, or now is not a datetime.
    """
    now = _to_time(now, "now")
    rows = list(
        _closed_positions(account_id).filter(square_off_time__lte=now).values_list(
            "side", "entry_price", "square_off_price", "quantity", "square_off_time"
        )
    )

    start_of_year = timezone.localtime(now).replace(
        month=1, day=1, hour=0, minute=0, second=0, microsecond=0
    )
    result = {}
    for label, months in _PNL_PERIODS.items():
        if label == "ALL":
            since = None
        elif label == "YTD":
            since = start_of_year
        else:
            since = _months_ago(now, months)
        result[label] = _sum_pnl(
            row[:4] for row in rows if since is None or row[4] >= since
        )
    return result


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


def square_off_position(position_id, price, square_off_time=None, quantity=None):
    """
    Close all or part of an OPEN position at the given price.

    - BUY position:  sells the shares, cash goes UP by quantity x price
                     (SELL cash transaction, positive amount).
    - SELL position: buys the shares back, cash goes DOWN by quantity x price
                     (BUY cash transaction, negative amount).

    Full close (quantity is None or equals the position's quantity):
        the position itself is marked CLOSED.

    Partial close (quantity is less than the position's quantity):
        the position is split in two:
          - the original keeps the remaining shares and stays OPEN,
          - a NEW position is saved for the closed shares, with the same
            stock, account, side, entry_price and entry_time, marked CLOSED.
        The cash transaction points at the new CLOSED position.

    Everything happens in one database transaction (all or nothing).

    Args:
        position_id: id of the position to close.
        price: current price per share above 0, max 2 decimal places.
        square_off_time: optional datetime, defaults to now. Can't be before
            the position's entry_time.
        quantity: optional whole number of shares to close (1 up to the
            position's quantity). Defaults to all of them.

    Returns:
        {
            "position": <CLOSED position dict for the shares just closed>,
            "remaining_position": <still-OPEN original position dict for a
                                   partial close, None for a full close>,
            "account": <updated account dict>,
            "realized_pnl": profit (+) or loss (-) on the closed shares, as a Decimal,
        }

    Raises:
        ValueError: if an input is invalid, the position doesn't exist or is
            already closed, quantity is more than the position holds, or
            (for a SELL position) the account doesn't have enough cash to buy
            the shares back (nothing is saved).
    """
    price = _to_price(price)
    square_off_time = _to_time(square_off_time, "square_off_time")
    if quantity is not None:
        quantity = _to_quantity(quantity)

    with transaction.atomic():
        position = Position.objects.filter(position_id=position_id).first()
        if position is None:
            raise ValueError(f"position {position_id!r} not found")
        if position.status == Position.Status.CLOSED:
            raise ValueError(f"position {position_id!r} is already closed")
        if position.account_id_id is None:
            raise ValueError(f"position {position_id!r} has no account")
        if square_off_time < position.entry_time:
            raise ValueError("square_off_time can't be before the position's entry_time")

        if quantity is None:
            quantity = position.quantity
        if quantity > position.quantity:
            raise ValueError(
                f"can't close {quantity} shares, position {position_id!r} only has {position.quantity}"
            )

        # Each UPDATE below re-checks status and quantity, so two square offs
        # at the same time can't close the same shares twice.
        if quantity == position.quantity:
            changed = Position.objects.filter(
                position_id=position_id,
                status=Position.Status.OPEN,
                quantity=quantity,
            ).update(
                status=Position.Status.CLOSED,
                square_off_price=price,
                square_off_time=square_off_time,
            )
        else:
            changed = Position.objects.filter(
                position_id=position_id,
                status=Position.Status.OPEN,
                quantity__gt=quantity,
            ).update(quantity=F("quantity") - quantity)
        if changed == 0:
            raise ValueError(
                f"position {position_id!r} was changed by another square off, try again"
            )

        if quantity == position.quantity:
            closed_position = position
            remaining_position = None
        else:
            closed_position = Position.objects.create(
                stock_id_id=position.stock_id_id,
                account_id_id=position.account_id_id,
                side=position.side,
                quantity=quantity,
                entry_price=position.entry_price,
                entry_time=position.entry_time,
                square_off_price=price,
                square_off_time=square_off_time,
                status=Position.Status.CLOSED,
            )
            remaining_position = position

        value = price * quantity
        if position.side == Position.Side.BUY:
            cash_change = value   # selling the shares we own pays us
            txn_type = CTransaction.Transaction_Type.SELL
        else:
            cash_change = -value  # buying the shorted shares back costs us
            txn_type = CTransaction.Transaction_Type.BUY
        realized_pnl = _pnl(position.side, position.entry_price, price, quantity)

        account = _change_cash(position.account_id_id, cash_change)
        CTransaction.objects.create(
            account_id=account,
            position_id=closed_position,
            txn_type=txn_type,
            amount=cash_change,
        )
        closed_position.refresh_from_db()
        if remaining_position is not None:
            remaining_position.refresh_from_db()

    return {
        "position": _position_to_dict(closed_position),
        "remaining_position": (
            _position_to_dict(remaining_position) if remaining_position else None
        ),
        "account": _account_to_dict(account),
        "realized_pnl": realized_pnl,
    }
