"""
Logger class

"""

import logging 
import logging.config
import sys
from pathlib import Path
from typing import Optional

def setup_logging(
    log_level: str = "INFO",
    log_file: Optional[str] = None,
    log_format: Optional[str] = None,
) -> None:
    """
    Setup logging configuration

    Args:
            log_level:  Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
            log_file:   Optional log file path
            log_format: Optional custom log format
    """

    if log_format is None:
        # filename and line number added
        log_format = "%(asctime)s - %(levelname)s - %(name)s [%(filename)s:%(lineno)d] - %(message)s"



    # Create root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper()))

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, log_level.upper()))
    formatter = logging.Formatter(log_format)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # File handler (optional)
    if log_file:
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(getattr(logging, log_level.upper()))
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)

def get_logger(name: str) -> logging.Logger:
    """
    Gets a logger instance.

        Args:
    name: Logger name (typically __name__)

    Returns:
        Logger instance
    """
    return logging.getLogger(name)