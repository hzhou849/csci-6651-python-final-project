
# --- Error handling ---
class YfStock(Exception):
    """Base exception for stock data retrieval errors."""
    pass
class InvalidTickerError(YfStock):
    """Raised when ticker symbol input is invalid"""
    pass
class YfStockDataError(YfStock):
    """Raised when historical data cannot be retrieved."""
    pass
