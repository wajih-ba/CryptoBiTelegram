"""
notifier.py — Telegram Notification Module
============================================
Sends trade signal alerts and portfolio updates to a Telegram chat via the
Bot API.  Falls back gracefully if Telegram is disabled or credentials are
missing so the bot still runs without notifications.

Message format (HTML):
  🟢 BUY Signal — BTCUSDT
  💰 Price   : $65,432.1234
  📊 Fast MA : $65,100.0000
  📉 Slow MA : $64,800.0000
  💹 PnL     : +123.45 USDT
  🕐 Time    : 2024-01-01T12:00:00+00:00

Setup:
  1. Message @BotFather on Telegram → create a new bot → copy the token.
  2. Send any message to your bot, then call:
       https://api.telegram.org/bot<TOKEN>/getUpdates
     to find your chat_id.
  3. Put both values in your .env file.
"""

from __future__ import annotations

import time
from typing import Optional

import requests

from config import TelegramConfig
from logger import get_logger
from strategy import Signal, StrategyResult
from utils import format_price, format_pnl, now_iso, retry

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Telegram notifier
# ---------------------------------------------------------------------------

class TelegramNotifier:
    """
    Sends messages to a Telegram chat using the Bot API send_message endpoint.

    Args:
        cfg: TelegramConfig with bot_token, chat_id, etc.
    """

    _API_BASE = "https://api.telegram.org/bot{token}/sendMessage"

    def __init__(self, cfg: TelegramConfig, real_trading: bool = False) -> None:
        self.cfg = cfg
        self.real_trading = real_trading
        self._enabled = self._check_enabled()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def send_signal(
        self,
        result: StrategyResult,
        pnl: float,
        balance: float,
    ) -> bool:
        """
        Send a trade signal notification.

        Args:
            result:  StrategyResult containing symbol, signal, price, MAs.
            pnl:     Current total PnL in USDT (for context).
            balance: Current virtual USDT balance.

        Returns:
            True if the message was sent successfully, False otherwise.
        """
        if not self._enabled or result.signal == Signal.HOLD:
            return False

        emoji  = "🟢" if result.signal == Signal.BUY else "🔴"
        action = result.signal.value
        mode_str = "LIVE" if self.real_trading else "Signal"

        text = (
            f"{emoji} <b>{action} {mode_str} — {result.symbol}</b>\n\n"
            f"💰 <b>Price   :</b> <code>${format_price(result.price)}</code>\n"
            f"📊 <b>Fast MA :</b> <code>${format_price(result.fast_ma)}</code>\n"
            f"📉 <b>Slow MA :</b> <code>${format_price(result.slow_ma)}</code>\n"
            f"💹 <b>Total PnL:</b> <code>{format_pnl(pnl)} USDT</code>\n"
            f"🏦 <b>Balance :</b> <code>${format_price(balance, 2)}</code>\n"
            f"🕐 <b>Time    :</b> <code>{now_iso()}</code>"
        )

        return self._send(text)

    def send_startup(self, pairs: list[str], strategy_desc: str, balance: float) -> bool:
        """
        Send a startup notification so you know the bot has come online.

        Args:
            pairs:         List of trading pairs being monitored.
            strategy_desc: Human-readable strategy description.
            balance:       Starting virtual balance.

        Returns:
            True on success, False otherwise.
        """
        if not self._enabled:
            return False

        pairs_str = ", ".join(pairs)
        bot_title = "Crypto Live Trading Bot" if self.real_trading else "Crypto Paper Trading Bot"
        footer_str = "⚠️ <b>Running in LIVE TRADING mode — REAL funds at risk!</b>" if self.real_trading else "<i>Running in PAPER TRADING mode — no real funds at risk.</i>"

        text = (
            f"🤖 <b>{bot_title} — STARTED</b>\n\n"
            f"📈 <b>Pairs    :</b> <code>{pairs_str}</code>\n"
            f"⚙️ <b>Strategy :</b> <code>{strategy_desc}</code>\n"
            f"💰 <b>Balance  :</b> <code>${format_price(balance, 2)}</code>\n"
            f"🕐 <b>Time     :</b> <code>{now_iso()}</code>\n\n"
            f"{footer_str}"
        )
        return self._send(text)

    def send_summary(self, summary: dict) -> bool:
        """
        Send a portfolio summary notification.

        Args:
            summary: Dict produced by PaperTrader.summary_dict().

        Returns:
            True on success, False otherwise.
        """
        if not self._enabled:
            return False

        pnl_emoji = "📈" if summary["total_pnl"] >= 0 else "📉"
        title_str = "Live Portfolio Summary (Binance)" if self.real_trading else "Portfolio Summary"
        mode_footer = "⚡️ <b>Mode: LIVE TRADING</b>" if self.real_trading else "📊 <b>Mode: PAPER TRADING</b>"

        text = (
            f"{pnl_emoji} <b>{title_str}</b>\n\n"
            f"🏦 <b>Balance       :</b> <code>${format_price(summary['balance'], 2)}</code>\n"
            f"💼 <b>Total Equity  :</b> <code>${format_price(summary['equity'], 2)}</code>\n"
            f"💹 <b>Total PnL     :</b> <code>{format_pnl(summary['total_pnl'])} USDT</code>\n"
            f"✅ <b>Realised PnL  :</b> <code>{format_pnl(summary['realised_pnl'])} USDT</code>\n"
            f"⏳ <b>Unrealised PnL:</b> <code>{format_pnl(summary['unrealised_pnl'])} USDT</code>\n"
            f"📂 <b>Open Positions:</b> <code>{summary['open_positions']}</code>\n"
            f"🔄 <b>Total Trades  :</b> <code>{summary['trade_count']}</code>\n"
            f"🕐 <b>Time          :</b> <code>{now_iso()}</code>\n\n"
            f"{mode_footer}"
        )
        return self._send(text)

    def send_error(self, message: str) -> bool:
        """
        Send an error alert.

        Args:
            message: Error description.

        Returns:
            True on success, False otherwise.
        """
        if not self._enabled:
            return False

        text = f"⚠️ <b>Bot Error</b>\n\n<code>{message}</code>\n🕐 {now_iso()}"
        return self._send(text)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _check_enabled(self) -> bool:
        """
        Validate that Telegram is properly configured.

        Returns:
            True if enabled and credentials are present, False otherwise.
        """
        if not self.cfg.enabled:
            log.info("Telegram notifications are disabled in config.")
            return False

        if not self.cfg.bot_token or not self.cfg.chat_id:
            log.warning(
                "Telegram is enabled but TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID "
                "is missing from .env — notifications will be skipped."
            )
            return False

        log.info("Telegram notifier ready — chat_id=%s", self.cfg.chat_id)
        return True

    @retry(max_attempts=3, delay_seconds=3, exceptions=(requests.RequestException,))
    def _send(self, text: str) -> bool:
        """
        POST a message to the Telegram Bot API.

        Args:
            text: HTML-formatted message text.

        Returns:
            True on success, False on API-level failure.
        """
        url = self._API_BASE.format(token=self.cfg.bot_token)
        payload = {
            "chat_id":    self.cfg.chat_id,
            "text":       text,
            "parse_mode": self.cfg.parse_mode,
        }

        try:
            response = requests.post(url, json=payload, timeout=10)
            response.raise_for_status()
            data = response.json()
            if not data.get("ok"):
                log.error("Telegram API returned ok=false: %s", data)
                return False
            log.debug("Telegram message sent successfully.")
            return True
        except requests.HTTPError as exc:
            log.error("Telegram HTTP error %s: %s", exc.response.status_code, exc)
            raise
        except requests.RequestException as exc:
            log.error("Telegram request failed: %s", exc)
            raise
