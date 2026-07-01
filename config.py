"""
config.py — Configuration Loader
=================================
Loads settings from config.json and sensitive credentials from the .env file.
Provides a single Config dataclass used across all modules.
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Resolve project paths relative to this file so the bot can be run from
# any working directory.
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
ENV_PATH = BASE_DIR / ".env"

# Load .env before reading environment variables
load_dotenv(dotenv_path=ENV_PATH)


# ---------------------------------------------------------------------------
# Dataclass — mirrors the schema of config.json
# ---------------------------------------------------------------------------

@dataclass
class BinanceConfig:
    base_url: str = "https://api.binance.com"
    klines_limit: int = 100
    request_timeout: int = 10
    max_retries: int = 3
    retry_delay_seconds: int = 5
    real_trading: bool = False
    api_key: str = field(default_factory=lambda: os.getenv("BINANCE_API_KEY", ""))
    api_secret: str = field(default_factory=lambda: os.getenv("BINANCE_API_SECRET", ""))



@dataclass
class TelegramConfig:
    enabled: bool = True
    parse_mode: str = "HTML"
    # Read from .env — never store tokens in config.json
    bot_token: str = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", ""))
    chat_id: str = field(default_factory=lambda: os.getenv("TELEGRAM_CHAT_ID", ""))


@dataclass
class LoggingConfig:
    log_dir: str = "logs"
    log_file: str = "bot.log"
    level: str = "INFO"
    max_bytes: int = 5_242_880   # 5 MB
    backup_count: int = 3


@dataclass
class Config:
    trading_pairs: List[str] = field(default_factory=lambda: ["BTCUSDT", "ETHUSDT"])
    interval: str = "1h"
    fast_ma_period: int = 10
    slow_ma_period: int = 30
    initial_balance: float = 10_000.0
    trade_size_percent: float = 10.0
    loop_interval_seconds: int = 60

    binance: BinanceConfig = field(default_factory=BinanceConfig)
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------

def load_config(path: Path = CONFIG_PATH) -> Config:
    """
    Parse config.json and return a populated Config dataclass.
    Missing keys fall back to dataclass defaults.

    Args:
        path: Path to config.json (default: sibling of this file).

    Returns:
        Fully populated Config instance.

    Raises:
        FileNotFoundError: If config.json does not exist.
        json.JSONDecodeError: If config.json contains invalid JSON.
    """
    if not path.exists():
        raise FileNotFoundError(
            f"config.json not found at {path}. "
            "Copy the provided config.json template and fill in your settings."
        )

    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)

    # --- Binance sub-config ---
    binance_raw = raw.get("binance", {})
    binance = BinanceConfig(
        base_url=binance_raw.get("base_url", BinanceConfig.base_url),
        klines_limit=binance_raw.get("klines_limit", BinanceConfig.klines_limit),
        request_timeout=binance_raw.get("request_timeout", BinanceConfig.request_timeout),
        max_retries=binance_raw.get("max_retries", BinanceConfig.max_retries),
        retry_delay_seconds=binance_raw.get("retry_delay_seconds", BinanceConfig.retry_delay_seconds),
        real_trading=binance_raw.get("real_trading", False),
        api_key=os.getenv("BINANCE_API_KEY", ""),
        api_secret=os.getenv("BINANCE_API_SECRET", ""),
    )

    # --- Telegram sub-config ---
    telegram_raw = raw.get("telegram", {})
    telegram = TelegramConfig(
        enabled=telegram_raw.get("enabled", True),
        parse_mode=telegram_raw.get("parse_mode", "HTML"),
        # Always source secrets from environment variables
        bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
    )

    # --- Logging sub-config ---
    logging_raw = raw.get("logging", {})
    log_cfg = LoggingConfig(
        log_dir=logging_raw.get("log_dir", "logs"),
        log_file=logging_raw.get("log_file", "bot.log"),
        level=logging_raw.get("level", "INFO"),
        max_bytes=logging_raw.get("max_bytes", 5_242_880),
        backup_count=logging_raw.get("backup_count", 3),
    )

    return Config(
        trading_pairs=raw.get("trading_pairs", ["BTCUSDT", "ETHUSDT"]),
        interval=raw.get("interval", "1h"),
        fast_ma_period=raw.get("fast_ma_period", 10),
        slow_ma_period=raw.get("slow_ma_period", 30),
        initial_balance=raw.get("initial_balance", 10_000.0),
        trade_size_percent=raw.get("trade_size_percent", 10.0),
        loop_interval_seconds=raw.get("loop_interval_seconds", 60),
        binance=binance,
        telegram=telegram,
        logging=log_cfg,
    )
