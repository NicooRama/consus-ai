"""consus-ai — multi-agent voice assistant."""

from core import config
from stockear import StockearService, StockearToolkit, stockear_agent

__version__ = "0.1.0"

__all__ = [
    "config",
    "StockearService",
    "StockearToolkit",
    "stockear_agent",
]
