"""
exchange.py — Binance Public REST API Client
=============================================
Fetches candlestick (klines) data and the latest ticker price from the
Binance public API.  No API keys are required for these endpoints.

All requests are automatically retried on transient failures using the
@retry decorator from utils.py.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Dict, List, Optional
from urllib.parse import urlencode

import pandas as pd
import requests

from config import BinanceConfig
from logger import get_logger
from utils import retry, timestamp_to_dt

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Binance REST client
# ---------------------------------------------------------------------------

class BinanceClient:
    """
    Thin wrapper around the Binance public REST API.

    Attributes:
        cfg: BinanceConfig instance holding the base URL, timeouts, etc.
    """

    # Klines column order as returned by the Binance API
    _KLINE_COLUMNS = [
        "open_time", "open", "high", "low", "close", "volume",
        "close_time", "quote_volume", "trades",
        "taker_buy_base_vol", "taker_buy_quote_vol", "ignore",
    ]

    def __init__(self, cfg: BinanceConfig) -> None:
        self.cfg = cfg
        # Persistent session for connection reuse and keep-alive
        self._session = requests.Session()
        self._session.headers.update({"Content-Type": "application/json"})
        log.debug("BinanceClient initialised — base_url=%s", cfg.base_url)

    # ------------------------------------------------------------------
    # Public methods
    # ------------------------------------------------------------------

    def get_klines(
        self,
        symbol: str,
        interval: str = "1h",
        limit: Optional[int] = None,
    ) -> pd.DataFrame:
        """
        Fetch candlestick data for a trading pair.

        Args:
            symbol:   Trading pair, e.g. "BTCUSDT".
            interval: Kline interval string, e.g. "1m", "5m", "1h", "1d".
            limit:    Number of candles to fetch (default from config).

        Returns:
            DataFrame with OHLCV columns, indexed by open_time (UTC).

        Raises:
            requests.HTTPError: On non-2xx responses.
            RuntimeError:       If the parsed DataFrame is empty.
        """
        limit = limit or self.cfg.klines_limit
        params = {"symbol": symbol.upper(), "interval": interval, "limit": limit}
        log.debug("Fetching klines — symbol=%s interval=%s limit=%d", symbol, interval, limit)

        raw = self._get("/api/v3/klines", params=params)

        df = pd.DataFrame(raw, columns=self._KLINE_COLUMNS)
        if df.empty:
            raise RuntimeError(f"Empty klines response for {symbol}")

        # Convert types
        numeric_cols = ["open", "high", "low", "close", "volume"]
        df[numeric_cols] = df[numeric_cols].astype(float)
        df["open_time"] = df["open_time"].apply(timestamp_to_dt)
        df.set_index("open_time", inplace=True)

        log.debug("Fetched %d candles for %s", len(df), symbol)
        return df

    def get_price(self, symbol: str) -> float:
        """
        Fetch the latest ticker price for a trading pair.

        Args:
            symbol: Trading pair, e.g. "BTCUSDT".

        Returns:
            Current price as a float.

        Raises:
            requests.HTTPError: On non-2xx responses.
            KeyError:           If the response lacks the 'price' field.
        """
        params = {"symbol": symbol.upper()}
        data = self._get("/api/v3/ticker/price", params=params)
        price = float(data["price"])
        log.debug("Price for %s: %.6f", symbol, price)
        return price

    def get_prices_bulk(self, symbols: List[str]) -> Dict[str, float]:
        """
        Fetch the latest price for multiple symbols in a single API call.

        Args:
            symbols: List of trading pair strings.

        Returns:
            Dict mapping each symbol to its current price.
        """
        # The /api/v3/ticker/price endpoint returns all prices when no symbol
        # is specified; we then filter to the requested set.
        data: list = self._get("/api/v3/ticker/price", params={})
        upper_set = {s.upper() for s in symbols}
        return {
            item["symbol"]: float(item["price"])
            for item in data
            if item["symbol"] in upper_set
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def get_asset_balance(self, asset: str) -> float:
        """
        Fetch available free balance of a given asset (e.g. USDT, BTC).

        Args:
            asset: Asset name, e.g. "USDT" or "BTC".

        Returns:
            Free balance as a float.
        """
        data = self._request("GET", "/api/v3/account", signed=True)
        balances = data.get("balances", [])
        asset_upper = asset.upper()
        for b in balances:
            if b.get("asset") == asset_upper:
                return float(b.get("free", 0.0))
        return 0.0

    def create_market_order(
        self,
        symbol: str,
        side: str,
        quantity: Optional[float] = None,
        quote_order_qty: Optional[float] = None,
    ) -> dict:
        """
        Place a Spot Market order on Binance.

        Args:
            symbol:          Trading pair, e.g. "BTCUSDT".
            side:            "BUY" or "SELL".
            quantity:        Quantity of base asset to buy/sell (needed for SELL).
            quote_order_qty: Quantity of quote asset to spend (useful for BUY).

        Returns:
            Binance order response dictionary.
        """
        params = {
            "symbol": symbol.upper(),
            "side": side.upper(),
            "type": "MARKET",
        }
        if quantity is not None:
            params["quantity"] = f"{quantity:.8f}".rstrip("0").rstrip(".")
        if quote_order_qty is not None:
            params["quoteOrderQty"] = f"{quote_order_qty:.8f}".rstrip("0").rstrip(".")

        log.info("Sending live MARKET order — %s %s params=%s", side, symbol, params)
        return self._request("POST", "/api/v3/order", params=params, signed=True)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _sign(self, params: dict) -> str:
        """Generate HMAC SHA256 signature for signed endpoints."""
        query_string = urlencode(params)
        return hmac.new(
            self.cfg.api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()

    @retry(max_attempts=3, delay_seconds=5, exceptions=(requests.RequestException,))
    def _request(self, method: str, endpoint: str, params: Optional[dict] = None, signed: bool = False) -> any:
        """
        Perform an HTTP request against the Binance API, supporting signed requests.
        """
        params = params or {}
        headers = self._session.headers.copy()

        if signed:
            if not self.cfg.api_key or not self.cfg.api_secret:
                raise ValueError("Binance API key and secret must be configured for signed endpoints.")
            headers["X-MBX-APIKEY"] = self.cfg.api_key
            # Binance timestamp in milliseconds
            params["timestamp"] = int(time.time() * 1000)
            params["signature"] = self._sign(params)

        url = f"{self.cfg.base_url}{endpoint}"
        try:
            if method.upper() == "POST":
                response = self._session.post(
                    url,
                    params=params,
                    headers=headers,
                    timeout=self.cfg.request_timeout,
                )
            else:
                response = self._session.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=self.cfg.request_timeout,
                )
            response.raise_for_status()
            return response.json()
        except requests.HTTPError as exc:
            log.error("HTTP error from Binance [%s %s]: %s", method, url, exc)
            raise
        except requests.RequestException as exc:
            log.error("Request error [%s]: %s", url, exc)
            raise

    def _get(self, endpoint: str, params: dict) -> any:
        """Wrapper around _request for backward compatibility."""
        return self._request("GET", endpoint, params=params, signed=False)

    def close(self) -> None:
        """Close the underlying HTTP session."""
        self._session.close()
        log.debug("BinanceClient session closed.")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
