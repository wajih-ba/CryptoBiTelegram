"""
logger.py — Centralised Logging Setup
======================================
Configures a rotating file handler + a coloured console handler so that
log output is both persisted to disk and readable in the terminal.

Usage:
    from logger import get_logger
    log = get_logger(__name__)
    log.info("Bot started")
"""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path


# ---------------------------------------------------------------------------
# ANSI colour codes for console output
# ---------------------------------------------------------------------------
_COLOURS = {
    "DEBUG":    "\033[36m",   # Cyan
    "INFO":     "\033[32m",   # Green
    "WARNING":  "\033[33m",   # Yellow
    "ERROR":    "\033[31m",   # Red
    "CRITICAL": "\033[35m",   # Magenta
    "RESET":    "\033[0m",
}


class _ColourFormatter(logging.Formatter):
    """Applies ANSI colour codes to the log level name in console output."""

    _FMT = "[%(asctime)s] %(levelname)-8s | %(name)s | %(message)s"
    _DATE_FMT = "%Y-%m-%d %H:%M:%S"

    def format(self, record: logging.LogRecord) -> str:
        colour = _COLOURS.get(record.levelname, _COLOURS["RESET"])
        reset = _COLOURS["RESET"]
        record.levelname = f"{colour}{record.levelname}{reset}"
        formatter = logging.Formatter(self._FMT, datefmt=self._DATE_FMT)
        return formatter.format(record)


# ---------------------------------------------------------------------------
# Module-level state — only initialise once
# ---------------------------------------------------------------------------
_initialised = False


def setup_logging(
    log_dir: str = "logs",
    log_file: str = "bot.log",
    level: str = "INFO",
    max_bytes: int = 5_242_880,
    backup_count: int = 3,
) -> None:
    """
    Configure the root logger with a rotating file handler and a coloured
    console handler.  Call this once at bot start-up.

    Args:
        log_dir:      Directory where the log file is stored (created if absent).
        log_file:     Log file name inside log_dir.
        level:        Minimum log level (e.g. "INFO", "DEBUG").
        max_bytes:    Maximum size of a single log file before rotation.
        backup_count: Number of rotated backup files to keep.
    """
    global _initialised
    if _initialised:
        return

    numeric_level = getattr(logging, level.upper(), logging.INFO)
    root = logging.getLogger()
    root.setLevel(numeric_level)

    plain_fmt = logging.Formatter(
        "[%(asctime)s] %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # --- Rotating file handler ---
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        filename=log_path / log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(plain_fmt)
    root.addHandler(file_handler)

    # --- Coloured console handler ---
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(_ColourFormatter())
    root.addHandler(console_handler)

    # Silence noisy third-party loggers
    for noisy in ("urllib3", "asyncio", "telegram", "httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    _initialised = True


def get_logger(name: str) -> logging.Logger:
    """
    Return a named child logger.  setup_logging() must have been called first.

    Args:
        name: Typically __name__ of the calling module.

    Returns:
        A configured Logger instance.
    """
    return logging.getLogger(name)
