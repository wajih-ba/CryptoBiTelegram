"""
simulator.py — Paper Trading Simulator
========================================
Simulates trade execution without touching real funds.

Tracks:
  - Virtual USDT balance
  - Open positions (per symbol)
  - Full trade history
  - Realised and unrealised PnL

Design notes:
  • One position per symbol at a time (long-only for simplicity).
  • Trade size is a configurable percentage of the current balance.
  • All prices come from the live exchange feed — no slippage modelling.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from logger import get_logger
from utils import format_price, format_pnl, now_utc

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class Position:
    """Represents an open long position on a single symbol."""
    symbol: str
    entry_price: float
    quantity: float           # Units of base asset bought
    entry_time: datetime = field(default_factory=now_utc)
    cost: float = 0.0         # USDT spent on entry (entry_price * quantity)

    def unrealised_pnl(self, current_price: float) -> float:
        """Calculate unrealised PnL at the given market price."""
        return (current_price - self.entry_price) * self.quantity

    def unrealised_pnl_pct(self, current_price: float) -> float:
        """Calculate unrealised PnL as a percentage of cost."""
        if self.cost == 0:
            return 0.0
        return (self.unrealised_pnl(current_price) / self.cost) * 100.0

    def __str__(self) -> str:
        return (
            f"Position({self.symbol} | qty={self.quantity:.6f} | "
            f"entry={format_price(self.entry_price)} | cost={format_price(self.cost)})"
        )


@dataclass
class Trade:
    """Immutable record of a completed trade (both entry and exit legs)."""
    symbol: str
    side: str                 # "BUY" or "SELL"
    price: float
    quantity: float
    value: float              # price * quantity in USDT
    realised_pnl: float       # 0.0 for BUY, actual PnL for SELL
    timestamp: datetime = field(default_factory=now_utc)
    balance_after: float = 0.0

    def __str__(self) -> str:
        pnl_str = format_pnl(self.realised_pnl) if self.side == "SELL" else "—"
        return (
            f"Trade({self.side} {self.symbol} | qty={self.quantity:.6f} | "
            f"price={format_price(self.price)} | pnl={pnl_str})"
        )


# ---------------------------------------------------------------------------
# Paper trading simulator
# ---------------------------------------------------------------------------

class PaperTrader:
    """
    Paper-trading engine that simulates BUY and SELL orders.

    Args:
        initial_balance:    Starting virtual USDT balance.
        trade_size_percent: Percentage of current balance to allocate per trade.
    """

    def __init__(self, initial_balance: float = 10_000.0, trade_size_percent: float = 10.0) -> None:
        self.initial_balance = initial_balance
        self.balance: float = initial_balance
        self.trade_size_percent = trade_size_percent

        # symbol → open Position
        self.positions: Dict[str, Position] = {}
        # Chronological list of all executed trades
        self.trade_history: List[Trade] = []

        log.info(
            "PaperTrader initialised — balance=$%.2f trade_size=%.1f%%",
            initial_balance, trade_size_percent,
        )

    # ------------------------------------------------------------------
    # Order execution
    # ------------------------------------------------------------------

    def execute_buy(self, symbol: str, price: float) -> Optional[Trade]:
        """
        Execute a paper BUY order for `symbol` at `price`.

        Skips if:
          • A position is already open for the symbol.
          • Insufficient balance to place a meaningful order.

        Args:
            symbol: Trading pair, e.g. "BTCUSDT".
            price:  Current market price.

        Returns:
            Trade record on success, None if skipped.
        """
        if symbol in self.positions:
            log.info("BUY skipped — position already open for %s", symbol)
            return None

        spend = self.balance * (self.trade_size_percent / 100.0)
        if spend < 1.0:
            log.warning("BUY skipped — insufficient balance ($%.4f) for %s", self.balance, symbol)
            return None

        quantity = spend / price
        self.balance -= spend

        pos = Position(symbol=symbol, entry_price=price, quantity=quantity, cost=spend)
        self.positions[symbol] = pos

        trade = Trade(
            symbol=symbol,
            side="BUY",
            price=price,
            quantity=quantity,
            value=spend,
            realised_pnl=0.0,
            balance_after=self.balance,
        )
        self.trade_history.append(trade)

        log.info(
            "📥 BUY  %s | qty=%.6f @ %s | spent=$%.2f | balance=$%.2f",
            symbol, quantity, format_price(price), spend, self.balance,
        )
        return trade

    def execute_sell(self, symbol: str, price: float) -> Optional[Trade]:
        """
        Execute a paper SELL order for `symbol` at `price`.

        Skips if there is no open position for the symbol.

        Args:
            symbol: Trading pair, e.g. "BTCUSDT".
            price:  Current market price.

        Returns:
            Trade record on success, None if skipped.
        """
        pos = self.positions.get(symbol)
        if pos is None:
            log.info("SELL skipped — no open position for %s", symbol)
            return None

        proceeds = pos.quantity * price
        realised_pnl = proceeds - pos.cost
        self.balance += proceeds

        del self.positions[symbol]

        trade = Trade(
            symbol=symbol,
            side="SELL",
            price=price,
            quantity=pos.quantity,
            value=proceeds,
            realised_pnl=realised_pnl,
            balance_after=self.balance,
        )
        self.trade_history.append(trade)

        log.info(
            "📤 SELL %s | qty=%.6f @ %s | proceeds=$%.2f | pnl=%s | balance=$%.2f",
            symbol, pos.quantity, format_price(price),
            proceeds, format_pnl(realised_pnl), self.balance,
        )
        return trade

    # ------------------------------------------------------------------
    # Portfolio summary
    # ------------------------------------------------------------------

    def total_equity(self, current_prices: Dict[str, float]) -> float:
        """
        Calculate total portfolio value (balance + open positions marked to market).

        Args:
            current_prices: Dict mapping symbol to current price.

        Returns:
            Total equity in USDT.
        """
        open_value = sum(
            pos.quantity * current_prices.get(sym, pos.entry_price)
            for sym, pos in self.positions.items()
        )
        return self.balance + open_value

    def total_pnl(self, current_prices: Dict[str, float]) -> float:
        """
        Calculate total PnL (realised + unrealised).

        Args:
            current_prices: Dict mapping symbol to current price.

        Returns:
            PnL relative to initial_balance.
        """
        return self.total_equity(current_prices) - self.initial_balance

    def realised_pnl(self) -> float:
        """Return the sum of all realised PnL from closed trades."""
        return sum(t.realised_pnl for t in self.trade_history if t.side == "SELL")

    def unrealised_pnl(self, current_prices: Dict[str, float]) -> float:
        """Return the combined unrealised PnL of all open positions."""
        return sum(
            pos.unrealised_pnl(current_prices.get(sym, pos.entry_price))
            for sym, pos in self.positions.items()
        )

    # ------------------------------------------------------------------
    # Reporting helpers
    # ------------------------------------------------------------------

    def print_summary(self, current_prices: Dict[str, float]) -> None:
        """Log a human-readable portfolio summary to the console/log file."""
        equity = self.total_equity(current_prices)
        pnl    = self.total_pnl(current_prices)
        r_pnl  = self.realised_pnl()
        u_pnl  = self.unrealised_pnl(current_prices)

        log.info("=" * 55)
        log.info("📊 Portfolio Summary")
        log.info("   Balance      : $%s", format_price(self.balance, 2))
        log.info("   Total Equity : $%s", format_price(equity, 2))
        log.info("   Total PnL    : %s USDT", format_pnl(pnl))
        log.info("   Realised PnL : %s USDT", format_pnl(r_pnl))
        log.info("   Unrealised   : %s USDT", format_pnl(u_pnl))
        log.info("   Open Positions (%d):", len(self.positions))
        for sym, pos in self.positions.items():
            cp = current_prices.get(sym, pos.entry_price)
            log.info(
                "     • %s qty=%.6f entry=%s current=%s upnl=%s",
                sym, pos.quantity,
                format_price(pos.entry_price),
                format_price(cp),
                format_pnl(pos.unrealised_pnl(cp)),
            )
        log.info("   Trades executed : %d", len(self.trade_history))
        log.info("=" * 55)

    def summary_dict(self, current_prices: Dict[str, float]) -> dict:
        """
        Return a dict representation of the portfolio state.
        Useful for passing data to the notifier.
        """
        return {
            "balance":        self.balance,
            "equity":         self.total_equity(current_prices),
            "total_pnl":      self.total_pnl(current_prices),
            "realised_pnl":   self.realised_pnl(),
            "unrealised_pnl": self.unrealised_pnl(current_prices),
            "open_positions": len(self.positions),
            "trade_count":    len(self.trade_history),
        }
