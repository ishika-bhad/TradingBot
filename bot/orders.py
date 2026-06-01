"""
orders.py - High-level order management layer.

Wraps BinanceFuturesClient with business logic:
  • build and validate order payloads
  • pretty-print request summaries and responses
  • return structured OrderResult objects
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, Optional

from .client import BinanceFuturesClient, BinanceAPIError
from .validators import validate_all, ValidationError
from .logging_config import get_logger

logger = get_logger("orders")


# ── Result dataclass ───────────────────────────────────────────────────────────

@dataclass
class OrderResult:
    success: bool
    order_id: Optional[int] = None
    client_order_id: Optional[str] = None
    symbol: Optional[str] = None
    side: Optional[str] = None
    order_type: Optional[str] = None
    status: Optional[str] = None
    orig_qty: Optional[str] = None
    executed_qty: Optional[str] = None
    avg_price: Optional[str] = None
    price: Optional[str] = None
    raw_response: Dict[str, Any] = field(default_factory=dict)
    error_message: Optional[str] = None

    # For stop-limit orders
    stop_price: Optional[str] = None


# ── Formatting helpers ─────────────────────────────────────────────────────────

def _fmt_summary(params: Dict[str, Any]) -> str:
    lines = ["", "  ┌─ ORDER REQUEST ─────────────────────────────"]
    for k, v in params.items():
        lines.append(f"  │  {k:<18}: {v}")
    lines.append("  └─────────────────────────────────────────────")
    return "\n".join(lines)


def _fmt_result(result: OrderResult) -> str:
    if not result.success:
        return f"\n  ✗  ORDER FAILED: {result.error_message}\n"

    lines = ["", "  ┌─ ORDER RESPONSE ────────────────────────────"]
    fields = [
        ("orderId",       result.order_id),
        ("clientOrderId", result.client_order_id),
        ("symbol",        result.symbol),
        ("side",          result.side),
        ("type",          result.order_type),
        ("status",        result.status),
        ("origQty",       result.orig_qty),
        ("executedQty",   result.executed_qty),
        ("avgPrice",      result.avg_price),
        ("price",         result.price),
        ("stopPrice",     result.stop_price),
    ]
    for label, value in fields:
        if value is not None:
            lines.append(f"  │  {label:<18}: {value}")
    lines.append("  └─────────────────────────────────────────────")
    lines.append("  ✓  Order placed successfully!\n")
    return "\n".join(lines)


# ── OrderManager ──────────────────────────────────────────────────────────────

class OrderManager:
    """
    High-level interface for placing and managing futures orders.

    Parameters
    ----------
    client : BinanceFuturesClient
    """

    def __init__(self, client: BinanceFuturesClient) -> None:
        self._client = client

    # ── Core placement ─────────────────────────────────────────────────────

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: str | float | Decimal,
        price: Optional[str | float | Decimal] = None,
        stop_price: Optional[str | float | Decimal] = None,
        time_in_force: str = "GTC",
        reduce_only: bool = False,
    ) -> OrderResult:
        """
        Validate inputs, place an order, and return a structured OrderResult.

        Supported order types: MARKET, LIMIT, STOP, STOP_MARKET,
                               TAKE_PROFIT, TAKE_PROFIT_MARKET
        """
        # ── 1. Validate ────────────────────────────────────────────────────
        try:
            params = validate_all(
                symbol=symbol,
                side=side,
                order_type=order_type,
                quantity=quantity,
                price=price,
                stop_price=stop_price,
            )
        except ValidationError as exc:
            logger.warning("Validation failed: %s", exc)
            return OrderResult(success=False, error_message=str(exc))

        # Promote timeInForce for LIMIT; override if caller supplies it
        if params["type"] == "LIMIT":
            params["timeInForce"] = time_in_force

        if reduce_only:
            params["reduceOnly"] = "true"

        # ── 2. Print request summary ───────────────────────────────────────
        print(_fmt_summary(params))
        logger.info("Submitting order: %s", json.dumps({k: str(v) for k, v in params.items()}))

        # ── 3. Call exchange ───────────────────────────────────────────────
        try:
            raw = self._client.place_order(**params)
        except BinanceAPIError as exc:
            logger.error("Order placement error — code=%s  msg=%s", exc.code, exc)
            result = OrderResult(success=False, error_message=str(exc))
            print(_fmt_result(result))
            return result

        # ── 4. Build result ────────────────────────────────────────────────
        result = OrderResult(
            success=True,
            order_id=raw.get("orderId"),
            client_order_id=raw.get("clientOrderId"),
            symbol=raw.get("symbol"),
            side=raw.get("side"),
            order_type=raw.get("type"),
            status=raw.get("status"),
            orig_qty=raw.get("origQty"),
            executed_qty=raw.get("executedQty"),
            avg_price=raw.get("avgPrice"),
            price=raw.get("price"),
            stop_price=raw.get("stopPrice"),
            raw_response=raw,
        )

        logger.info(
            "Order placed — id=%s  status=%s  executedQty=%s  avgPrice=%s",
            result.order_id, result.status, result.executed_qty, result.avg_price,
        )
        print(_fmt_result(result))
        return result

    # ── Convenience wrappers ───────────────────────────────────────────────

    def market_order(
        self, symbol: str, side: str, quantity: str | float | Decimal
    ) -> OrderResult:
        """Place a MARKET order."""
        return self.place_order(symbol=symbol, side=side, order_type="MARKET", quantity=quantity)

    def limit_order(
        self,
        symbol: str,
        side: str,
        quantity: str | float | Decimal,
        price: str | float | Decimal,
        time_in_force: str = "GTC",
    ) -> OrderResult:
        """Place a LIMIT order."""
        return self.place_order(
            symbol=symbol,
            side=side,
            order_type="LIMIT",
            quantity=quantity,
            price=price,
            time_in_force=time_in_force,
        )

    def stop_limit_order(
        self,
        symbol: str,
        side: str,
        quantity: str | float | Decimal,
        price: str | float | Decimal,
        stop_price: str | float | Decimal,
        time_in_force: str = "GTC",
    ) -> OrderResult:
        """
        Place a STOP-LIMIT order (bonus order type).

        Parameters
        ----------
        price      : limit price once stop is triggered
        stop_price : trigger price
        """
        return self.place_order(
            symbol=symbol,
            side=side,
            order_type="STOP",
            quantity=quantity,
            price=price,
            stop_price=stop_price,
            time_in_force=time_in_force,
        )

    # ── Query helpers ──────────────────────────────────────────────────────

    def cancel_order(self, symbol: str, order_id: int) -> Dict[str, Any]:
        """Cancel an open order by ID."""
        try:
            result = self._client.cancel_order(symbol=symbol, order_id=order_id)
            logger.info("Order %s cancelled: %s", order_id, result.get("status"))
            return result
        except BinanceAPIError as exc:
            logger.error("Cancel failed: %s", exc)
            raise

    def list_open_orders(self, symbol: Optional[str] = None) -> Any:
        """Return open orders, optionally filtered by symbol."""
        orders = self._client.get_open_orders(symbol=symbol)
        count = len(orders) if isinstance(orders, list) else "?"
        logger.info("Open orders fetched: %s", count)
        return orders

    def get_account_info(self) -> Dict[str, Any]:
        """Return futures account summary."""
        info = self._client.get_account()
        balance = next(
            (a["balance"] for a in info.get("assets", []) if a.get("asset") == "USDT"),
            "N/A",
        )
        logger.info("Account info fetched — USDT balance: %s", balance)
        return info
