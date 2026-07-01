"""
strategy.py — Moving Average Crossover Strategy
=================================================
Calculates fast and slow Simple Moving Averages (SMA) over closing prices
and generates BUY / SELL / HOLD signals based on crossover events.

Strategy rules:
  - BUY  signal: fast MA crosses ABOVE slow MA (golden cross)
  - SELL signal: fast MA crosses BELOW slow MA (death cross)
  - HOLD signal: no crossover detected in the latest candle

All logic is pure and stateless — the module receives a DataFrame of OHLCV
data and returns a signal string.  No side-effects, easy to unit-test.
"""

from __future__ import annotations

from enum import Enum
from typing import NamedTuple, Optional

import pandas as pd

from logger import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Signal type
# ---------------------------------------------------------------------------

class Signal(str, Enum):
    """Possible signals produced by the strategy."""
    BUY  = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


class StrategyResult(NamedTuple):
    """Return value from the strategy analyser."""
    signal: Signal
    fast_ma: float          # Latest fast MA value
    slow_ma: float          # Latest slow MA value
    price: float            # Closing price of the most recent candle
    prev_fast_ma: float     # Previous bar fast MA (for crossover logic)
    prev_slow_ma: float     # Previous bar slow MA
    symbol: str


# ---------------------------------------------------------------------------
# Moving Average strategy
# ---------------------------------------------------------------------------

class MovingAverageCrossover:
    """
    Simple Moving Average (SMA) crossover strategy.

    Args:
        fast_period: Look-back window for the fast MA (default 10).
        slow_period: Look-back window for the slow MA (default 30).
    """

    def __init__(self, fast_period: int = 10, slow_period: int = 30) -> None:
        if fast_period >= slow_period:
            raise ValueError(
                f"fast_period ({fast_period}) must be less than "
                f"slow_period ({slow_period})."
            )
        self.fast_period = fast_period
        self.slow_period = slow_period
        log.info(
            "Strategy initialised — fast_MA=%d slow_MA=%d",
            fast_period, slow_period,
        )

    # ------------------------------------------------------------------
    # Core analysis
    # ------------------------------------------------------------------

    def analyse(self, df: pd.DataFrame, symbol: str) -> Optional[StrategyResult]:
        """
        Calculate MAs on the DataFrame and determine the latest signal.

        The DataFrame must contain at least (slow_period + 1) rows so that
        we can compare the current bar with the previous bar.

        Args:
            df:     OHLCV DataFrame with a numeric 'close' column.
            symbol: Trading pair label, used for logging.

        Returns:
            StrategyResult with the signal and indicator values,
            or None if there is insufficient data.
        """
        min_required = self.slow_period + 1
        if len(df) < min_required:
            log.warning(
                "%s: Not enough candles (%d < %d required). Skipping.",
                symbol, len(df), min_required,
            )
            return None

        # --- Calculate SMAs ---
        df = df.copy()
        df["fast_ma"] = df["close"].rolling(window=self.fast_period).mean()
        df["slow_ma"] = df["close"].rolling(window=self.slow_period).mean()

        # Drop NaN rows (the warm-up period)
        df.dropna(subset=["fast_ma", "slow_ma"], inplace=True)

        if len(df) < 2:
            log.warning("%s: Not enough non-NaN rows after MA calculation.", symbol)
            return None

        # Latest and previous bars
        latest  = df.iloc[-1]
        prev    = df.iloc[-2]

        fast_now  = latest["fast_ma"]
        slow_now  = latest["slow_ma"]
        fast_prev = prev["fast_ma"]
        slow_prev = prev["slow_ma"]
        price     = latest["close"]

        signal = self._crossover_signal(fast_now, slow_now, fast_prev, slow_prev)

        log.debug(
            "%s | price=%.4f fast_MA=%.4f slow_MA=%.4f signal=%s",
            symbol, price, fast_now, slow_now, signal.value,
        )

        return StrategyResult(
            signal=signal,
            fast_ma=fast_now,
            slow_ma=slow_now,
            price=price,
            prev_fast_ma=fast_prev,
            prev_slow_ma=slow_prev,
            symbol=symbol,
        )

    # ------------------------------------------------------------------
    # Signal helpers
    # ------------------------------------------------------------------

    def _crossover_signal(
        self,
        fast_now: float,
        slow_now: float,
        fast_prev: float,
        slow_prev: float,
    ) -> Signal:
        """
        Determine the crossover signal by comparing the relative position
        of the fast MA vs the slow MA on the current and previous bars.

        Golden cross (BUY):  fast was below slow, now fast is above slow.
        Death cross (SELL):  fast was above slow, now fast is below slow.
        """
        was_above = fast_prev > slow_prev
        is_above  = fast_now  > slow_now

        if not was_above and is_above:
            log.info("🟢 GOLDEN CROSS detected — BUY signal")
            return Signal.BUY
        elif was_above and not is_above:
            log.info("🔴 DEATH CROSS detected — SELL signal")
            return Signal.SELL

        return Signal.HOLD

    # ------------------------------------------------------------------
    # Convenience
    # ------------------------------------------------------------------

    def describe(self) -> str:
        """Return a human-readable description of the strategy parameters."""
        return (
            f"MA Crossover | fast={self.fast_period} bars | slow={self.slow_period} bars"
        )
