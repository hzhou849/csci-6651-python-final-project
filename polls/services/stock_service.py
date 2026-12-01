import re

from polls.models import Stock

# A ticker like AMZN, BRK.B or BF-B: up to 10 letters / digits / "." / "-".
_TICKER_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,9}$")


def _stock_to_dict(stock):
    """Turn a Stock row into a plain dict"""
    return {
        "ticker_id": stock.ticker_id,      # e.g. "AMZN"
        "stock_name": stock.stock_name,
    }


def _parse_ticker(ticker_id):
    """
    Check ticker_id looks like a ticker (e.g. "AMZN") and return it uppercase.

    Raises:
        ValueError: if ticker_id is not a valid ticker.
    """
    cleaned = ticker_id.strip().upper() if isinstance(ticker_id, str) else ""
    if not _TICKER_PATTERN.match(cleaned):
        raise ValueError(f"ticker_id must look like 'AMZN', got {ticker_id!r}")
    return cleaned


def get_all_stocks():
    """Return every stock as a list of dicts, sorted by ticker_id."""
    return [_stock_to_dict(s) for s in Stock.objects.order_by("ticker_id")]


def get_stock(ticker_id):
    """
    Return one stock as a dict, or None if it isn't in the database.

    Raises:
        ValueError: if ticker_id is not a valid ticker.
    """
    stock = Stock.objects.filter(ticker_id=_parse_ticker(ticker_id)).first()
    return _stock_to_dict(stock) if stock else None


def get_or_create_stock(ticker_id, stock_name=None):
    """
    Return the stock as a dict, adding it to the database first if it's new.

    Args:
        ticker_id: e.g. "AMZN" (case doesn't matter).
        stock_name: optional, e.g. "Amazon.com, Inc.". Only used when the stock
            is new; defaults to the ticker if not given.

    Raises:
        ValueError: if ticker_id or stock_name is invalid.
    """
    ticker_id = _parse_ticker(ticker_id)

    stock_name = (stock_name or "").strip() or ticker_id
    if len(stock_name) > 255:
        raise ValueError("stock_name must be at most 255 characters")

    stock, _ = Stock.objects.get_or_create(
        ticker_id=ticker_id,
        defaults={"stock_name": stock_name},
    )
    return _stock_to_dict(stock)
