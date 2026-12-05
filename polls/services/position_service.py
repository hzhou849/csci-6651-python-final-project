import calendar
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from polls.models import Account, CTransaction, Position

from .account_service import _account_to_dict, _to_money
from .stock_service import _parse_ticker, get_or_create_stock


def _position_to_dict(position):
    """Turn a Position row into a plain dict"""
    return {
        "account_id": position.account_id,
        "ticker_id": position.ticker_id,          # e.g. "AMZN"
        "quantity": position.quantity,            # shares held right now
        # total_cost / quantity, rounded to 4 decimals for display
        "average_price": round(position.average_price, 4),
        "total_cost": position.total_cost,        # what was paid for the shares held
        "opened_at": position.opened_at,
        "updated_at": position.updated_at,
    }


def get_all_positions(account_id=None, ticker_id=None):
    """
    Return the positions (stocks currently held) as a list of dicts,
    sorted by account_id, then ticker_id.

    Args:
        account_id: optional, only get positions for this account.
        ticker_id: optional, e.g. "AMZN" (case doesn't matter), only get
            positions in that stock.

    Raises:
        ValueError: if ticker_id is not a valid ticker.
    """
    positions = Position.objects.all()

    if account_id is not None:
        positions = positions.filter(account_id=account_id)

    if ticker_id is not None:
        positions = positions.filter(ticker_id=_parse_ticker(ticker_id))

    positions = positions.order_by("account_id", "ticker_id")
    return [_position_to_dict(p) for p in positions]


def get_position(account_id, ticker_id):
    """
    Return what an account holds of one stock as a dict, or None if it
    doesn't hold any.

    Raises:
        ValueError: if ticker_id is not a valid ticker.
    """
    position = Position.objects.filter(
        account_id=account_id, ticker_id=_parse_ticker(ticker_id)
    ).first()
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


def buy_stock(account_id, ticker_id, quantity, price, stock_name=None, trade_time=None):
    """
    Buy shares of a stock. If the account already holds that stock, the new
    shares are added to its position and the average price is updated:

        average_price = (old total_cost + quantity x price) / (old quantity + quantity)

    In one database transaction (all or nothing) this:
      1. adds the stock to the Stock table if it isn't there yet,
      2. checks the account has enough cash and takes quantity x price out,
      3. creates the position, or adds to it if the account already holds it,
      4. saves a BUY cash transaction with the ticker, quantity, price and
         amount = -(quantity x price).

    Args:
        account_id: id of the account that is buying.
        ticker_id: e.g. "AMZN" (case doesn't matter).
        quantity: whole number of shares above 0.
        price: price per share above 0, max 2 decimal places.
        stock_name: optional, saved only if the stock is new (defaults to the ticker).
        trade_time: optional datetime of the buy, defaults to now.

    Returns:
        {"position": <position dict after the buy>, "account": <updated account dict>}

    Raises:
        ValueError: if an input is invalid, the account doesn't exist, or the
            account doesn't have enough cash (nothing is saved).
    """
    quantity = _to_quantity(quantity)
    price = _to_price(price)
    trade_time = _to_time(trade_time, "trade_time")
    cost = price * quantity  # price has max 2 decimals, so cost does too

    with transaction.atomic():
        ticker_id = get_or_create_stock(ticker_id, stock_name)["ticker_id"]
        account = _change_cash(account_id, -cost)

        # Add to the position if it exists (in one UPDATE, so two buys at the
        # same time both count), otherwise start a new one.
        added = Position.objects.filter(account_id=account_id, ticker_id=ticker_id).update(
            quantity=F("quantity") + quantity,
            total_cost=F("total_cost") + cost,
            updated_at=trade_time,
        )
        if added == 0:
            Position.objects.create(
                account_id=account_id,
                ticker_id=ticker_id,
                quantity=quantity,
                total_cost=cost,
                opened_at=trade_time,
                updated_at=trade_time,
            )

        CTransaction.objects.create(
            account=account,
            txn_type=CTransaction.Transaction_Type.BUY,
            amount=-cost,  # money out is negative
            txn_time=trade_time,
            ticker_id=ticker_id,
            quantity=quantity,
            price=price,
        )
        position = Position.objects.get(account_id=account_id, ticker_id=ticker_id)

    return {"position": _position_to_dict(position), "account": _account_to_dict(account)}


def sell_stock(account_id, ticker_id, quantity, price, trade_time=None):
    """
    Sell shares of a stock the account holds.

    The shares sold are valued at the position's average price, so:

        realized_pnl = quantity x price - (cost of the shares sold)

    Selling every share deletes the position. Selling some keeps it with the
    same average price and fewer shares.

    In one database transaction (all or nothing) this:
      1. lowers the position's quantity (or deletes it if all are sold),
      2. adds quantity x price to the account's cash,
      3. saves a SELL cash transaction with the ticker, quantity, price,
         amount = +(quantity x price) and the realized_pnl.

    Args:
        account_id: id of the account that is selling.
        ticker_id: e.g. "AMZN" (case doesn't matter).
        quantity: whole number of shares above 0, up to what the account holds.
        price: price per share above 0, max 2 decimal places.
        trade_time: optional datetime of the sale, defaults to now.

    Returns:
        {
            "position": <position dict after the sale, or None if all were sold>,
            "account": <updated account dict>,
            "realized_pnl": profit (+) or loss (-) on the shares sold, as a Decimal,
        }

    Raises:
        ValueError: if an input is invalid, the account doesn't exist, doesn't
            hold the stock, or holds fewer shares than quantity (nothing is saved).
    """
    ticker_id = _parse_ticker(ticker_id)
    quantity = _to_quantity(quantity)
    price = _to_price(price)
    trade_time = _to_time(trade_time, "trade_time")

    with transaction.atomic():
        position = Position.objects.filter(account_id=account_id, ticker_id=ticker_id).first()
        if position is None:
            if not Account.objects.filter(account_id=account_id).exists():
                raise ValueError(f"account {account_id!r} not found")
            raise ValueError(f"account {account_id!r} doesn't hold any {ticker_id}")
        if quantity > position.quantity:
            raise ValueError(
                f"can't sell {quantity} {ticker_id}, account {account_id!r} only holds {position.quantity}"
            )

        held, total_cost = position.quantity, position.total_cost
        # Only change the row if it still has the quantity and cost we just
        # read, so two sales at the same time can't sell the same shares.
        same_position = Position.objects.filter(
            # account_id=account_id, ticker_id=ticker_id, quantity=held, total_cost=total_cost: I had to delete total_cost
            account_id=account_id, ticker_id=ticker_id, quantity=held
        )
        if quantity == held:
            cost_of_sold = total_cost
            changed, _ = same_position.delete()
        else:
            # Share of the cost for the shares sold, at the average price.
            # Rounded to cents because money is stored with 2 decimals; the
            # rest of the cost stays with the shares still held, so nothing is lost.
            cost_of_sold = round(total_cost * quantity / held, 2)
            changed = same_position.update(
                quantity=held - quantity,
                total_cost=total_cost - cost_of_sold,
                updated_at=trade_time,
            )
        if changed == 0:
            raise ValueError(
                f"{ticker_id} position of account {account_id!r} was changed by another trade, try again"
            )

        proceeds = price * quantity
        realized_pnl = proceeds - cost_of_sold

        account = _change_cash(account_id, proceeds)
        CTransaction.objects.create(
            account=account,
            txn_type=CTransaction.Transaction_Type.SELL,
            amount=proceeds,  # money in is positive
            txn_time=trade_time,
            ticker_id=ticker_id,
            quantity=quantity,
            price=price,
            realized_pnl=realized_pnl,
        )
        remaining = Position.objects.filter(account_id=account_id, ticker_id=ticker_id).first()

    return {
        "position": _position_to_dict(remaining) if remaining else None,
        "account": _account_to_dict(account),
        "realized_pnl": realized_pnl,
    }


def _sell_transactions(account_id):
    """SELL cash transactions of an account, or ValueError if the account doesn't exist."""
    if not Account.objects.filter(account_id=account_id).exists():
        raise ValueError(f"account {account_id!r} not found")
    return CTransaction.objects.filter(
        account_id=account_id, txn_type=CTransaction.Transaction_Type.SELL
    )


def _sum_money(amounts):
    """Add up Decimals to a 2-decimal total."""
    # Added up in Python with Decimal (not in SQL) so the total is exact.
    return round(sum(amounts, Decimal("0.00")), 2)


def get_realized_pnl(account_id, since=None, until=None):
    """
    Return the account's total profit (+) or loss (-) from its sales, as a
    Decimal. Shares still held are not counted (they haven't been sold yet).
    Returns Decimal("0.00") if nothing has been sold.

    Args:
        account_id: id of the account.
        since: optional datetime, only count sales at or after it.
        until: optional datetime, only count sales at or before it.

    Raises:
        ValueError: if the account doesn't exist, or since/until is not a datetime.
    """
    sells = _sell_transactions(account_id)
    for name, value in (("since", since), ("until", until)):
        if value is not None and not isinstance(value, datetime):
            raise ValueError(f"{name} must be a datetime, got {value!r}")
    if since is not None:
        sells = sells.filter(txn_time__gte=since)
    if until is not None:
        sells = sells.filter(txn_time__lte=until)

    return _sum_money(sells.values_list("realized_pnl", flat=True))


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
    based on when each sale happened:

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
        _sell_transactions(account_id)
        .filter(txn_time__lte=now)
        .values_list("realized_pnl", "txn_time")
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
        result[label] = _sum_money(
            pnl for pnl, sold_at in rows if since is None or sold_at >= since
        )
    return result
