"""
helper functions module

file: config/helpers.py
"""

import re
from config.exceptions import *

def validate_ticker(ticker: str) -> bool:
    """
    Helper function to validate ticker symbol
    """
    cleaned_ticker = ticker.strip().upper()
    if not re.fullmatch( r"[A-Z0-9^][A-Z0-9.-]{0,19}", ticker):
        raise InvalidTickerError("Invalid ticker symbol format")

    return True
