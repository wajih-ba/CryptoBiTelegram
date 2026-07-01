"""
utils.py — Shared Helper Utilities
====================================
Small, pure helper functions used across the bot that don't belong to any
single domain module.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Callable, TypeVar

from logger import get_logger

log = get_logger(__name__)

# Generic return type for the retry decorator
_T = TypeVar("_T")


# ---------------------------------------------------------------------------
# Retry decorator
# ---------------------------------------------------------------------------

def retry(
    max_attempts: int = 3,
    delay_seconds: float = 5.0,
    exceptions: tuple = (Exception,),
) -> Callable:
    """
    Decorator factory that retries a function on specified exceptions.

    Args:
        max_attempts:   Total number of attempts (including the first try).
        delay_seconds:  Seconds to wait between attempts.
        exceptions:     Tuple of exception types that trigger a retry.

    Returns:
        Decorated function that auto-retries on failure.

    Example:
        @retry(max_attempts=3, delay_seconds=5)
        def fetch_data():
            ...
    """
    def decorator(func: Callable[..., _T]) -> Callable[..., _T]:
        def wrapper(*args: Any, **kwargs: Any) -> _T:
            last_exc: Exception | None = None
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:
                    last_exc = exc
                    log.warning(
                        "Attempt %d/%d failed for '%s': %s",
                        attempt, max_attempts, func.__name__, exc,
                    )
                    if attempt < max_attempts:
                        log.info("Retrying in %.1f seconds…", delay_seconds)
                        time.sleep(delay_seconds)
            # All attempts exhausted — re-raise the last exception
            raise last_exc  # type: ignore[misc]
        return wrapper
    return decorator


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def format_price(price: float, decimals: int = 4) -> str:
    """
    Format a price to a fixed number of decimal places with thousand-separator.

    Args:
        price:    The raw price value.
        decimals: Number of decimal places (default 4).

    Returns:
        Human-readable price string, e.g. "65,432.1234".
    """
    return f"{price:,.{decimals}f}"


def format_pnl(pnl: float) -> str:
    """
    Format a PnL value with a leading + for positive numbers.

    Args:
        pnl: Profit-or-loss value.

    Returns:
        Formatted string, e.g. "+123.45" or "-67.89".
    """
    sign = "+" if pnl >= 0 else ""
    return f"{sign}{pnl:,.2f}"


def now_utc() -> datetime:
    """Return the current UTC datetime (timezone-aware)."""
    return datetime.now(tz=timezone.utc)


def now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return now_utc().isoformat(timespec="seconds")


def timestamp_to_dt(ms_timestamp: int) -> datetime:
    """
    Convert a Binance millisecond epoch timestamp to a UTC datetime.

    Args:
        ms_timestamp: Milliseconds since Unix epoch.

    Returns:
        timezone-aware UTC datetime.
    """
    return datetime.fromtimestamp(ms_timestamp / 1000, tz=timezone.utc)


def pct_change(old: float, new: float) -> float:
    """
    Calculate percentage change between two values.

    Args:
        old: Starting value.
        new: Ending value.

    Returns:
        Percentage change, e.g. 5.0 for a 5 % gain.
        Returns 0.0 if old is zero to avoid division errors.
    """
    if old == 0:
        return 0.0
    return ((new - old) / old) * 100.0
