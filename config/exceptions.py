
# --- Error handling ---
class TradeError(Exception):
    """Base exception for stock data retrieval errors."""
    pass
class InvalidTickerError(TradeError):
    """Raised when ticker symbol input is invalid"""
    pass
class YfStockDataError(TradeError):
    """Raised when historical data cannot be retrieved."""
    pass

class InvalidTradeError(TradeError):
    """Raised when invalid trade is made"""

class AccountInfoError(TradeError):
    """Raised when Account issue from trade"""