"""
main.py — Crypto Paper Trading Bot Entry Point
================================================
Orchestrates the bot loop:
  1. Load config and initialise all components.
  2. On each tick, fetch klines for every configured symbol.
  3. Run the MA crossover strategy to obtain a signal.
  4. Simulate BUY / SELL execution via the paper trader.
  5. Send Telegram notifications on actionable signals.
  6. Print a portfolio summary at configurable intervals.

Run:
    python main.py

The bot runs indefinitely until you press Ctrl+C.
"""

from __future__ import annotations

import signal
import sys
import time
from typing import Dict

import schedule

from config import load_config
from exchange import BinanceClient
from logger import get_logger, setup_logging
from notifier import TelegramNotifier
from simulator import PaperTrader
from live_trader import LiveTrader
from strategy import MovingAverageCrossover, Signal
from utils import now_iso

# ---------------------------------------------------------------------------
# We need to set up logging BEFORE importing other modules that use it.
# A temporary basic config is used until the full config is loaded.
# ---------------------------------------------------------------------------
import logging
logging.basicConfig(level=logging.INFO)


def main() -> None:
    """Main entry point — loads config, wires components, starts the bot loop."""

    # --- 1. Load configuration ---
    try:
        cfg = load_config()
    except (FileNotFoundError, ValueError) as exc:
        logging.critical("Failed to load configuration: %s", exc)
        sys.exit(1)

    # --- 2. Initialise logging from config ---
    setup_logging(
        log_dir=cfg.logging.log_dir,
        log_file=cfg.logging.log_file,
        level=cfg.logging.level,
        max_bytes=cfg.logging.max_bytes,
        backup_count=cfg.logging.backup_count,
    )
    log = get_logger(__name__)

    log.info("=" * 55)
    log.info("  🤖 Crypto Paper Trading Bot  ")
    log.info("  Educational use only — NO real trades  ")
    log.info("=" * 55)
    log.info("Trading pairs : %s", ", ".join(cfg.trading_pairs))
    log.info("Interval      : %s", cfg.interval)
    log.info("Initial bal.  : $%.2f", cfg.initial_balance)
    log.info("Trade size    : %.1f%%", cfg.trade_size_percent)
    log.info("Fast MA       : %d bars", cfg.fast_ma_period)
    log.info("Slow MA       : %d bars", cfg.slow_ma_period)

    # --- 3. Instantiate components ---
    client   = BinanceClient(cfg.binance)
    strategy = MovingAverageCrossover(cfg.fast_ma_period, cfg.slow_ma_period)
    if cfg.binance.real_trading:
        trader = LiveTrader(
            client=client,
            initial_balance=cfg.initial_balance,
            trade_size_percent=cfg.trade_size_percent,
            trading_pairs=cfg.trading_pairs,
        )
    else:
        trader = PaperTrader(cfg.initial_balance, cfg.trade_size_percent)
    notifier = TelegramNotifier(cfg.telegram, cfg.binance.real_trading)

    # --- 4. Send startup notification ---
    notifier.send_startup(
        pairs=cfg.trading_pairs,
        strategy_desc=strategy.describe(),
        balance=cfg.initial_balance,
    )

    # --- 5. Define the per-tick job ---
    def run_tick() -> None:
        """
        Executed on every scheduler tick:
          - Fetch latest prices.
          - Run strategy for each pair.
          - Execute paper trades on signals.
          - Notify on BUY/SELL.
        """
        log.info("-" * 40)
        log.info("⏱  Tick @ %s", now_iso())

        # Collect current prices for portfolio valuation
        current_prices: Dict[str, float] = {}
        try:
            current_prices = client.get_prices_bulk(cfg.trading_pairs)
        except Exception as exc:
            log.error("Failed to fetch bulk prices: %s", exc)
            return

        for symbol in cfg.trading_pairs:
            try:
                # --- Fetch candles ---
                df = client.get_klines(symbol, interval=cfg.interval)

                # --- Run strategy ---
                result = strategy.analyse(df, symbol)
                if result is None:
                    continue  # Not enough data yet

                # --- Execute paper trade ---
                trade = None
                if result.signal == Signal.BUY:
                    trade = trader.execute_buy(symbol, result.price)
                elif result.signal == Signal.SELL:
                    trade = trader.execute_sell(symbol, result.price)

                # --- Notify on actionable signal ---
                if trade is not None:
                    summary = trader.summary_dict(current_prices)
                    notifier.send_signal(
                        result=result,
                        pnl=summary["total_pnl"],
                        balance=summary["balance"],
                    )

            except Exception as exc:
                log.error("Error processing %s: %s", symbol, exc, exc_info=True)
                notifier.send_error(f"Error on {symbol}: {exc}")

        # --- Portfolio snapshot ---
        trader.print_summary(current_prices)

    # --- 6. Schedule the summary notification (every hour) ---
    def send_hourly_summary() -> None:
        """Send a Telegram portfolio summary once per hour."""
        try:
            prices = client.get_prices_bulk(cfg.trading_pairs)
            notifier.send_summary(trader.summary_dict(prices))
        except Exception as exc:
            log.error("Failed to send hourly summary: %s", exc)

    schedule.every().hour.at(":00").do(send_hourly_summary)

    # --- 7. Graceful shutdown on SIGINT / SIGTERM ---
    def shutdown(signum, frame) -> None:
        log.info("Shutdown signal received — closing connections…")
        client.close()
        prices = {}
        try:
            prices = client.get_prices_bulk(cfg.trading_pairs)
        except Exception:
            pass
        trader.print_summary(prices)
        notifier.send_summary(trader.summary_dict(prices))
        log.info("Bot stopped. Goodbye! 👋")
        sys.exit(0)

    signal.signal(signal.SIGINT,  shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    # --- 8. Run immediately on startup then loop ---
    log.info("▶  Starting bot loop (interval=%ds)…", cfg.loop_interval_seconds)
    run_tick()  # First tick immediately

    schedule.every(cfg.loop_interval_seconds).seconds.do(run_tick)

    while True:
        schedule.run_pending()
        time.sleep(1)


if __name__ == "__main__":
    main()
