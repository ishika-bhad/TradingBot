"""
client.py - Low-level Binance Futures Testnet REST client.

Responsibilities
────────────────
• Build and sign every request (HMAC-SHA256).
• Send HTTP requests with retry / timeout logic.
• Log the full request (redacted) and raw response.
• Raise BinanceAPIError on non-2xx or exchange error codes.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .logging_config import get_logger

logger = get_logger("client")

TESTNET_BASE_URL = "https://testnet.binancefuture.com"
DEFAULT_TIMEOUT = 10  # seconds
MAX_RETRIES = 3


class BinanceAPIError(Exception):
    """Raised when Binance returns a non-2xx status or an error payload."""

    def __init__(self, message: str, code: Optional[int] = None, status_code: Optional[int] = None):
        super().__init__(message)
        self.code = code                # Binance error code  (-XXXX)
        self.status_code = status_code  # HTTP status


def _build_session(max_retries: int = MAX_RETRIES) -> requests.Session:
    """Return a Session with an automatic retry adapter."""
    session = requests.Session()
    retry = Retry(
        total=max_retries,
        backoff_factor=0.5,
        status_forcelist=[500, 502, 503, 504],
        allowed_methods=["GET", "POST", "DELETE"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class BinanceFuturesClient:
    """
    Minimal async-free client for Binance USDT-M Futures Testnet.

    Parameters
    ----------
    api_key     : str  – your Testnet API key
    api_secret  : str  – your Testnet API secret
    base_url    : str  – override if you switch environments
    timeout     : int  – per-request timeout in seconds
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        base_url: str = TESTNET_BASE_URL,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        if not api_key or not api_secret:
            raise ValueError("api_key and api_secret must not be empty.")
        self._api_key = api_key
        self._api_secret = api_secret.encode()
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._session = _build_session()
        self._session.headers.update({"X-MBX-APIKEY": self._api_key})
        logger.info("BinanceFuturesClient initialised — base_url=%s", self._base_url)

    # ── Signing helpers ────────────────────────────────────────────────────

    def _sign(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Add timestamp + signature to a param dict (mutates and returns it)."""
        params["timestamp"] = int(time.time() * 1000)
        query = urlencode(params)
        sig = hmac.new(self._api_secret, query.encode(), hashlib.sha256).hexdigest()
        params["signature"] = sig
        return params

    # ── HTTP helpers ───────────────────────────────────────────────────────

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        signed: bool = True,
    ) -> Any:
        """
        Core request dispatcher.

        Logs the sanitised request and the full response, then either
        returns the parsed JSON or raises BinanceAPIError.
        """
        url = f"{self._base_url}{path}"
        params = params or {}

        if signed:
            params = self._sign(params)

        # Log request (never log the signature itself in production)
        safe_params = {k: v for k, v in params.items() if k not in ("signature",)}
        logger.debug("→ %s %s  params=%s", method.upper(), path, safe_params)

        try:
            response = self._session.request(
                method,
                url,
                params=params if method.upper() == "GET" else None,
                data=params if method.upper() in ("POST", "DELETE") else None,
                timeout=self._timeout,
            )
        except requests.exceptions.ConnectionError as exc:
            logger.error("Network error reaching %s: %s", url, exc)
            raise BinanceAPIError(f"Network error: {exc}") from exc
        except requests.exceptions.Timeout:
            logger.error("Request to %s timed out after %ss", url, self._timeout)
            raise BinanceAPIError(f"Request timed out ({self._timeout}s).")

        logger.debug("← HTTP %s  body=%s", response.status_code, response.text[:500])

        # Parse JSON
        try:
            data = response.json()
        except ValueError:
            logger.error("Non-JSON response: %s", response.text[:200])
            raise BinanceAPIError(
                f"Unexpected non-JSON response (HTTP {response.status_code}).",
                status_code=response.status_code,
            )

        # Exchange-level errors come back as {"code": -XXXX, "msg": "..."}
        if not response.ok or (isinstance(data, dict) and "code" in data and data["code"] < 0):
            code = data.get("code") if isinstance(data, dict) else None
            msg = data.get("msg", response.text) if isinstance(data, dict) else response.text
            logger.error("Binance API error — code=%s  msg=%s", code, msg)
            raise BinanceAPIError(msg, code=code, status_code=response.status_code)

        return data

    # ── Public API surface ─────────────────────────────────────────────────

    def get_exchange_info(self) -> Dict[str, Any]:
        """Fetch exchange metadata (symbols, filters, etc.)."""
        return self._request("GET", "/fapi/v1/exchangeInfo", signed=False)

    def get_account(self) -> Dict[str, Any]:
        """Fetch futures account information."""
        return self._request("GET", "/fapi/v2/account")

    def get_position_risk(self, symbol: Optional[str] = None) -> Any:
        """Fetch current position risk for all or a specific symbol."""
        params = {}
        if symbol:
            params["symbol"] = symbol
        return self._request("GET", "/fapi/v2/positionRisk", params=params)

    def place_order(self, **kwargs) -> Dict[str, Any]:
        """
        Place a new futures order.

        All keyword arguments are forwarded directly to POST /fapi/v1/order.
        Required: symbol, side, type, quantity
        Optional: price, stopPrice, timeInForce, reduceOnly, …
        """
        # Convert Decimal to string for JSON serialisation
        params = {k: str(v) for k, v in kwargs.items()}
        logger.info("Placing order: %s", params)
        return self._request("POST", "/fapi/v1/order", params=params)

    def cancel_order(self, symbol: str, order_id: int) -> Dict[str, Any]:
        """Cancel an open order by orderId."""
        params = {"symbol": symbol, "orderId": order_id}
        logger.info("Cancelling order %s for %s", order_id, symbol)
        return self._request("DELETE", "/fapi/v1/order", params=params)

    def get_order(self, symbol: str, order_id: int) -> Dict[str, Any]:
        """Query a specific order status."""
        params = {"symbol": symbol, "orderId": order_id}
        return self._request("GET", "/fapi/v1/order", params=params)

    def get_open_orders(self, symbol: Optional[str] = None) -> Any:
        """Return all open orders, optionally filtered by symbol."""
        params = {}
        if symbol:
            params["symbol"] = symbol
        return self._request("GET", "/fapi/v1/openOrders", params=params)
