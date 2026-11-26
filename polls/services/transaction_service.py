from polls.models import CTransaction


def _transaction_to_dict(txn):
    """Turn a CTransaction row into a plain dict"""
    return {
        "txn_id": txn.txn_id,
        "account_id": txn.account_id_id,
        "position_id": txn.position_id_id,   # None for DEPOSIT / WITHDRAW
        "txn_type": txn.txn_type,
        "amount": txn.amount,                # + money in, - money out
        "txn_time": txn.txn_time,
    }


def get_all_transactions(account_id=None, txn_type=None):
    """
    Return every cash transaction as a list of dicts, newest first.

    Args:
        account_id: optional, only get transactions for this account.
        txn_type: optional, "DEPOSIT", "WITHDRAW", "BUY" or "SELL"
            (case doesn't matter).

    Raises:
        ValueError: if txn_type is not one of the allowed types.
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

    transactions = transactions.order_by("-txn_time", "-txn_id")
    return [_transaction_to_dict(t) for t in transactions]


def get_transaction(txn_id):
    """Return one cash transaction as a dict, or None if it doesn't exist."""
    txn = CTransaction.objects.filter(txn_id=txn_id).first()
    return _transaction_to_dict(txn) if txn else None
