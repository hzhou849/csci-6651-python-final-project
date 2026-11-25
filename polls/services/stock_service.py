import re

from polls.models import Stock

# EXCHANGE:TICKER, e.g. NASDAQ:AMZN, NYSE:BRK.B
_STOCK_ID_PATTERN = re.compile(r"^([A-Z]{1,10}):([A-Z0-9][A-Z0-9.\-]{0,9})$")


def _stock_to_dict(stock):
    """Turn a Stock row into a plain dict"""
    return {
        "stock_id": stock.stock_id,
        "exchange": stock.exchange,
        "ticker": stock.ticker,
        "stock_name": stock.stock_name,
    }


def _parse_stock_id(stock_id):
    """
    Check stock_id looks like EXCHANGE:TICKER and split it.

    Returns:
        (stock_id, exchange, ticker), all uppercase.

    Raises:
        ValueError: if stock_id is not in EXCHANGE:TICKER form.
    """
    cleaned = (stock_id or "").strip().upper()
    match = _STOCK_ID_PATTERN.match(cleaned)
    if match is None or len(cleaned) > 20:
        raise ValueError(f"stock_id must look like 'NASDAQ:AMZN', got {stock_id!r}")
    exchange, ticker = match.groups()
    return cleaned, exchange, ticker


def get_all_stocks():
    """Return every stock as a list of dicts, sorted by stock_id."""
    return [_stock_to_dict(s) for s in Stock.objects.order_by("stock_id")]


def get_stock(stock_id):
    """
    Return one stock as a dict, or None if it isn't in the database.

    Raises:
        ValueError: if stock_id is not in EXCHANGE:TICKER form.
    """
    stock_id, _, _ = _parse_stock_id(stock_id)
    stock = Stock.objects.filter(stock_id=stock_id).first()
    return _stock_to_dict(stock) if stock else None


def get_or_create_stock(stock_id, stock_name=None):
    """
    Return the stock as a dict, adding it to the database first if it's new.

    exchange and ticker are taken from stock_id ("NASDAQ:AMZN" gives
    exchange "NASDAQ", ticker "AMZN").

    Args:
        stock_id: "EXCHANGE:TICKER", e.g. "NASDAQ:AMZN" (case doesn't matter).
        stock_name: optional, e.g. "Amazon.com, Inc.". Only used when the stock
            is new; defaults to the ticker if not given.

    Raises:
        ValueError: if stock_id or stock_name is invalid.
    """
    stock_id, exchange, ticker = _parse_stock_id(stock_id)

    stock_name = (stock_name or "").strip() or ticker
    if len(stock_name) > 255:
        raise ValueError("stock_name must be at most 255 characters")

    stock, _ = Stock.objects.get_or_create(
        stock_id=stock_id,
        defaults={"exchange": exchange, "ticker": ticker, "stock_name": stock_name},
    )
    return _stock_to_dict(stock)
