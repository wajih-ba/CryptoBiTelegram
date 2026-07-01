"""
live_trader.py — Live Trading Execution Engine
================================================
Executes real Spot trades on Binance exchange.
"""

from __future__ import annotations

from typing import Dict, List, Optional
from datetime import datetime

from exchange import BinanceClient
from logger import get_logger
from simulator import Position, Trade
from utils import format_price, format_pnl, now_utc

log = get_logger(__name__)


class LiveTrader:
    """
    Live trading engine that executes real orders via Binance REST API.
    """

    def __init__(
        self,
        client: BinanceClient,
        initial_balance: float = 10_000.0,
        trade_size_percent: float = 10.0,
        trading_pairs: Optional[List[str]] = None,
    ) -> None:
        self.client = client
        self.initial_balance = initial_balance
        self.trade_size_percent = trade_size_percent
        self.trading_pairs = trading_pairs or ["BTCUSDT", "ETHUSDT", "BNBUSDT"]
        self.trade_history: List[Trade] = []

        log.info(
            "LiveTrader initialised — initial_balance=$%.2f trade_size=%.1f%%",
            initial_balance, trade_size_percent,
        )

    def _get_base_asset(self, symbol: str) -> str:
        """Extract base asset (e.g. BTC) from USDT symbol."""
        sym_upper = symbol.upper()
        if sym_upper.endswith("USDT"):
            return sym_upper[:-4]
        return sym_upper

    def execute_buy(self, symbol: str, price: float) -> Optional[Trade]:
        """
        Execute a live MARKET BUY order for `symbol`.
        """
        try:
            # 1. Fetch live USDT balance
            usdt_balance = self.client.get_asset_balance("USDT")
            spend = usdt_balance * (self.trade_size_percent / 100.0)

            # Binance has minimum order sizes (usually 10 USDT or 5 USDT depending on pair)
            if spend < 5.0:
                log.warning("BUY skipped — spend size ($%.2f) too small or balance insufficient", spend)
                return None

            log.info("Executing live BUY for %s, spending $%.2f USDT", symbol, spend)
            order = self.client.create_market_order(symbol=symbol, side="BUY", quote_order_qty=spend)

            # Extract details from response
            executed_qty = float(order.get("executedQty", 0.0))
            cummulative_quote_qty = float(order.get("cummulativeQuoteQty", 0.0))
            actual_price = cummulative_quote_qty / executed_qty if executed_qty > 0 else price

            trade = Trade(
                symbol=symbol,
                side="BUY",
                price=actual_price,
                quantity=executed_qty,
                value=cummulative_quote_qty,
                realised_pnl=0.0,
                balance_after=usdt_balance - cummulative_quote_qty,
            )
            self.trade_history.append(trade)

            log.info(
                "🚀 LIVE BUY SUCCESS %s | qty=%.6f @ %s | spent=$%.2f",
                symbol, executed_qty, format_price(actual_price), cummulative_quote_qty,
            )
            return trade

        except Exception as exc:
            log.error("Failed to execute live BUY for %s: %s", symbol, exc, exc_info=True)
            raise

    def execute_sell(self, symbol: str, price: float) -> Optional[Trade]:
        """
        Execute a live MARKET SELL order for all holdings of the base asset.
        """
        try:
            base_asset = self._get_base_asset(symbol)
            qty = self.client.get_asset_balance(base_asset)

            if qty <= 0:
                log.warning("SELL skipped — no live balance of %s to sell", base_asset)
                return None

            log.info("Executing live SELL for %s, selling %.6f %s", symbol, qty, base_asset)
            order = self.client.create_market_order(symbol=symbol, side="SELL", quantity=qty)

            # Extract details from response
            executed_qty = float(order.get("executedQty", 0.0))
            cummulative_quote_qty = float(order.get("cummulativeQuoteQty", 0.0))
            actual_price = cummulative_quote_qty / executed_qty if executed_qty > 0 else price
            usdt_balance = self.client.get_asset_balance("USDT")

            # Calculate a basic PnL based on trade history (best effort)
            realised_pnl = 0.0
            for t in reversed(self.trade_history):
                if t.symbol == symbol and t.side == "BUY":
                    realised_pnl = cummulative_quote_qty - (t.price * executed_qty)
                    break

            trade = Trade(
                symbol=symbol,
                side="SELL",
                price=actual_price,
                quantity=executed_qty,
                value=cummulative_quote_qty,
                realised_pnl=realised_pnl,
                balance_after=usdt_balance,
            )
            self.trade_history.append(trade)

            log.info(
                "🚀 LIVE SELL SUCCESS %s | qty=%.6f @ %s | proceeds=$%.2f | pnl=%s",
                symbol, executed_qty, format_price(actual_price),
                cummulative_quote_qty, format_pnl(realised_pnl),
            )
            return trade

        except Exception as exc:
            log.error("Failed to execute live SELL for %s: %s", symbol, exc, exc_info=True)
            raise

    def summary_dict(self, current_prices: Dict[str, float]) -> dict:
        """
        Build a summary dictionary of live exchange account balances.
        """
        try:
            usdt_balance = self.client.get_asset_balance("USDT")
            equity = usdt_balance
            open_positions_count = 0

            for sym in self.trading_pairs:
                base = self._get_base_asset(sym)
                qty = self.client.get_asset_balance(base)
                # Count open positions if value > $1 USDT
                val = qty * current_prices.get(sym, 0.0)
                if val > 1.0:
                    equity += val
                    open_positions_count += 1

            total_pnl = equity - self.initial_balance
            realised_pnl = sum(t.realised_pnl for t in self.trade_history if t.side == "SELL")

            return {
                "balance":        usdt_balance,
                "equity":         equity,
                "total_pnl":      total_pnl,
                "realised_pnl":   realised_pnl,
                "unrealised_pnl": total_pnl - realised_pnl,
                "open_positions": open_positions_count,
                "trade_count":    len(self.trade_history),
            }
        except Exception as exc:
            log.error("Failed to compile LiveTrader summary_dict: %s", exc)
            return {
                "balance":        0.0,
                "equity":         0.0,
                "total_pnl":      0.0,
                "realised_pnl":   0.0,
                "unrealised_pnl": 0.0,
                "open_positions": 0,
                "trade_count":    0,
            }

    def print_summary(self, current_prices: Dict[str, float]) -> None:
        """Log a human-readable live portfolio summary."""
        sd = self.summary_dict(current_prices)
        log.info("=" * 55)
        log.info("📊 LIVE Portfolio Summary (Binance)")
        log.info("   USDT Balance : $%s", format_price(sd["balance"], 2))
        log.info("   Total Equity : $%s", format_price(sd["equity"], 2))
        log.info("   Total PnL    : %s USDT", format_pnl(sd["total_pnl"]))
        log.info("   Open Positions (%d):", sd["open_positions"])
        for sym in self.trading_pairs:
            base = self._get_base_asset(sym)
            qty = self.client.get_asset_balance(base)
            val = qty * current_prices.get(sym, 0.0)
            if val > 1.0:
                log.info(
                    "     • %s qty=%.6f current=%s value=$%s",
                    sym, qty,
                    format_price(current_prices.get(sym, 0.0)),
                    format_price(val, 2)
                )
        log.info("   Trades executed : %d", sd["trade_count"])
        log.info("=" * 55)
