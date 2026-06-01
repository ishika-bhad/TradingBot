"""
validators.py - Input validation for order parameters.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Optional

from .logging_config import get_logger

logger = get_logger("validators")

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_MARKET", "STOP", "TAKE_PROFIT", "TAKE_PROFIT_MARKET"}


class ValidationError(ValueError):
    """Raised when user-supplied order parameters fail validation."""


def validate_symbol(symbol: str) -> str:
    """Normalise and basic-check the trading symbol."""
    symbol = symbol.strip().upper()
    if not symbol.isalpha() or len(symbol) < 5:
        raise ValidationError(
            f"Invalid symbol '{symbol}'. Expected an alphabetic string like BTCUSDT."
        )
    logger.debug("Symbol validated: %s", symbol)
    return symbol


def validate_side(side: str) -> str:
    """Validate order side (BUY / SELL)."""
    side = side.strip().upper()
    if side not in VALID_SIDES:
        raise ValidationError(
            f"Invalid side '{side}'. Must be one of: {', '.join(sorted(VALID_SIDES))}."
        )
    logger.debug("Side validated: %s", side)
    return side


def validate_order_type(order_type: str) -> str:
    """Validate order type."""
    order_type = order_type.strip().upper()
    if order_type not in VALID_ORDER_TYPES:
        raise ValidationError(
            f"Invalid order type '{order_type}'. "
            f"Must be one of: {', '.join(sorted(VALID_ORDER_TYPES))}."
        )
    logger.debug("Order type validated: %s", order_type)
    return order_type


def validate_quantity(quantity: str | float) -> Decimal:
    """Validate that quantity is a positive number."""
    try:
        qty = Decimal(str(quantity))
    except InvalidOperation:
        raise ValidationError(f"Invalid quantity '{quantity}'. Must be a positive number.")
    if qty <= 0:
        raise ValidationError(f"Quantity must be > 0, got {qty}.")
    logger.debug("Quantity validated: %s", qty)
    return qty


def validate_price(price: Optional[str | float], order_type: str) -> Optional[Decimal]:
    """
    Validate price.
    - Required for LIMIT and STOP orders.
    - Ignored (and warned) for MARKET orders.
    """
    order_type = order_type.upper()
    requires_price = order_type in {"LIMIT", "STOP", "TAKE_PROFIT"}

    if price is None:
        if requires_price:
            raise ValidationError(
                f"Price is required for {order_type} orders."
            )
        return None

    try:
        p = Decimal(str(price))
    except InvalidOperation:
        raise ValidationError(f"Invalid price '{price}'. Must be a positive number.")
    if p <= 0:
        raise ValidationError(f"Price must be > 0, got {p}.")

    if not requires_price:
        logger.warning(
            "Price %s supplied for %s order — it will be ignored by the exchange.",
            p, order_type,
        )

    logger.debug("Price validated: %s", p)
    return p


def validate_stop_price(
    stop_price: Optional[str | float], order_type: str
) -> Optional[Decimal]:
    """Validate stop price for STOP / TAKE_PROFIT orders."""
    order_type = order_type.upper()
    requires_stop = order_type in {"STOP", "STOP_MARKET", "TAKE_PROFIT", "TAKE_PROFIT_MARKET"}

    if stop_price is None:
        if requires_stop:
            raise ValidationError(
                f"stopPrice is required for {order_type} orders."
            )
        return None

    try:
        sp = Decimal(str(stop_price))
    except InvalidOperation:
        raise ValidationError(f"Invalid stopPrice '{stop_price}'. Must be a positive number.")
    if sp <= 0:
        raise ValidationError(f"stopPrice must be > 0, got {sp}.")

    logger.debug("Stop price validated: %s", sp)
    return sp


def validate_all(
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float,
    price: Optional[str | float] = None,
    stop_price: Optional[str | float] = None,
) -> dict:
    """
    Run all validations and return a clean parameter dict ready for the API.
    Raises ValidationError on the first problem found.
    """
    params = {
        "symbol": validate_symbol(symbol),
        "side": validate_side(side),
        "type": validate_order_type(order_type),
        "quantity": validate_quantity(quantity),
    }

    validated_price = validate_price(price, order_type)
    if validated_price is not None:
        params["price"] = validated_price

    validated_stop = validate_stop_price(stop_price, order_type)
    if validated_stop is not None:
        params["stopPrice"] = validated_stop

    # LIMIT orders must also specify timeInForce
    if params["type"] == "LIMIT":
        params.setdefault("timeInForce", "GTC")

    logger.info("All parameters validated successfully: %s", params)
    return params
