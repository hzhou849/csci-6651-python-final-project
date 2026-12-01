from polls.models import CTransaction

from .stock_service import _parse_ticker


def _transaction_to_dict(txn):
    """Turn a CTransaction row into a plain dict"""
    return {
        "txn_id": txn.txn_id,
        "account_id": txn.account_id,
        "txn_type": txn.txn_type,            # DEPOSIT / WITHDRAW / BUY / SELL
        "amount": txn.amount,                # + money in, - money out
        "txn_time": txn.txn_time,
        # Only for BUY / SELL, None for DEPOSIT / WITHDRAW:
        "ticker_id": txn.ticker_id,          # e.g. "AMZN"
        "quantity": txn.quantity,
        "price": txn.price,
        # Only for SELL, None otherwise:
        "realized_pnl": txn.realized_pnl,
    }


def get_all_transactions(account_id=None, txn_type=None, ticker_id=None):
    """
    Return every cash transaction as a list of dicts, newest first.

    Args:
        account_id: optional, only get transactions for this account.
        txn_type: optional, "DEPOSIT", "WITHDRAW", "BUY" or "SELL"
            (case doesn't matter).
        ticker_id: optional, e.g. "AMZN", only get buys / sells of that stock.

    Raises:
        ValueError: if txn_type is not one of the allowed types, or ticker_id
            is not a valid ticker.
    """
    transactions = CTransaction.objects.all()

    if account_id is not None:
        transactions = transactions.filter(account_id=account_id)

    if txn_type is not None:
        txn_type = txn_type.upper()
        if txn_type not in CTransaction.Transaction_Type.values:
            raise ValueError(
                f"txn_type must be one of {CTransaction.Transaction_Type.values}, got {txn_type!r}"
            )
        transactions = transactions.filter(txn_type=txn_type)

    if ticker_id is not None:
        transactions = transactions.filter(ticker_id=_parse_ticker(ticker_id))

    transactions = transactions.order_by("-txn_time", "-txn_id")
    return [_transaction_to_dict(t) for t in transactions]


def get_transaction(txn_id):
    """Return one cash transaction as a dict, or None if it doesn't exist."""
    txn = CTransaction.objects.filter(txn_id=txn_id).first()
    return _transaction_to_dict(txn) if txn else None
