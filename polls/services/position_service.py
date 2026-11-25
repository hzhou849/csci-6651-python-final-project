from polls.models import Position


def _position_to_dict(position):
    """Turn a Position row into a plain dict (easy to use with pandas / Streamlit)."""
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
