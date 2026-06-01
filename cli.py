#!/usr/bin/env python3
"""
cli.py - Command-line interface for the Binance Futures Testnet Trading Bot.

Credentials and settings are loaded automatically from .env (project root).
You can still override any value with a CLI flag or environment variable.

Usage examples
──────────────
  # Market BUY  (credentials come from .env)
  python cli.py order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001

  # Limit SELL
  python cli.py order --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.001 --price 70000

  # Stop-Limit BUY (bonus order type)
  python cli.py order --symbol ETHUSDT --side BUY --type STOP --quantity 0.01 \
         --price 3100 --stop-price 3050

  # List open orders
  python cli.py open-orders --symbol BTCUSDT

  # Cancel an order
  python cli.py cancel --symbol BTCUSDT --order-id 123456789

  # Account info
  python cli.py account

  # Verbose mode
  python cli.py --log-level DEBUG order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
"""

from __future__ import annotations

import json
import sys

import click

from bot.config import load_settings, ConfigError
from bot.logging_config import setup_logging, get_logger
from bot.client import BinanceFuturesClient, BinanceAPIError
from bot.orders import OrderManager

# ── Banner ─────────────────────────────────────────────────────────────────────

BANNER = r"""
  ██████╗ ██╗███╗   ██╗ █████╗ ███╗   ██╗ ██████╗███████╗
  ██╔══██╗██║████╗  ██║██╔══██╗████╗  ██║██╔════╝██╔════╝
  ██████╔╝██║██╔██╗ ██║███████║██╔██╗ ██║██║     █████╗
  ██╔══██╗██║██║╚██╗██║██╔══██║██║╚██╗██║██║     ██╔══╝
  ██████╔╝██║██║ ╚████║██║  ██║██║ ╚████║╚██████╗███████╗
  ╚═════╝ ╚═╝╚═╝  ╚═══╝╚═╝  ╚═╝╚═╝  ╚═══╝ ╚═════╝╚══════╝
  Futures Testnet Trading Bot  |  USDT-M  |  Testnet only
"""


# ── Shared context builder ─────────────────────────────────────────────────────

def _build_manager(log_level: str) -> tuple[OrderManager, object]:
    """Load .env settings, init logging, build client + manager."""
    try:
        settings = load_settings()
    except ConfigError as exc:
        click.echo(f"\n  ✗  Configuration error: {exc}\n", err=True)
        sys.exit(1)

    # CLI --log-level overrides .env LOG_LEVEL when explicitly passed
    effective_level = log_level or settings.log_level
    setup_logging(effective_level)
    logger = get_logger("cli")
    logger.debug("Settings loaded: %s", settings)

    client = BinanceFuturesClient(
        api_key=settings.api_key,
        api_secret=settings.api_secret,
        base_url=settings.base_url,
    )
    return OrderManager(client), logger


# ── CLI root ───────────────────────────────────────────────────────────────────

@click.group()
@click.option(
    "--log-level",
    default=None,
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
    help="Console log verbosity (overrides LOG_LEVEL in .env).",
)
@click.pass_context
def cli(ctx: click.Context, log_level: str | None) -> None:
    """
    Binance Futures Testnet Trading Bot.

    Credentials are loaded from the .env file in the project root.
    Copy .env.example → .env and fill in your Testnet API key/secret.
    """
    click.echo(BANNER)
    ctx.ensure_object(dict)
    ctx.obj["log_level"] = log_level  # may be None → settings.log_level used


# ── place order ────────────────────────────────────────────────────────────────

@cli.command("order")
@click.option("--symbol",      required=True, help="Trading pair, e.g. BTCUSDT.")
@click.option("--side",        required=True,
              type=click.Choice(["BUY", "SELL"], case_sensitive=False),
              help="Order side.")
@click.option("--type", "order_type", required=True,
              type=click.Choice(
                  ["MARKET", "LIMIT", "STOP", "STOP_MARKET",
                   "TAKE_PROFIT", "TAKE_PROFIT_MARKET"],
                  case_sensitive=False,
              ),
              help="Order type.")
@click.option("--quantity",    required=True, type=str, help="Order quantity (base asset).")
@click.option("--price",       default=None,  type=str, help="Limit price (required for LIMIT/STOP).")
@click.option("--stop-price",  default=None,  type=str, help="Stop trigger price (required for STOP*).")
@click.option("--tif", default="GTC",
              type=click.Choice(["GTC", "IOC", "FOK"], case_sensitive=False),
              show_default=True,
              help="Time-in-force for LIMIT orders.")
@click.option("--reduce-only", is_flag=True, default=False, help="Reduce-only flag.")
@click.pass_context
def place_order(
    ctx: click.Context,
    symbol: str,
    side: str,
    order_type: str,
    quantity: str,
    price: str | None,
    stop_price: str | None,
    tif: str,
    reduce_only: bool,
) -> None:
    """Place a new futures order (MARKET, LIMIT, STOP, …)."""
    manager, _ = _build_manager(ctx.obj["log_level"])
    result = manager.place_order(
        symbol=symbol,
        side=side,
        order_type=order_type,
        quantity=quantity,
        price=price,
        stop_price=stop_price,
        time_in_force=tif,
        reduce_only=reduce_only,
    )
    sys.exit(0 if result.success else 1)


# ── open orders ───────────────────────────────────────────────────────────────

@cli.command("open-orders")
@click.option("--symbol", default=None, help="Filter by symbol (optional).")
@click.pass_context
def open_orders(ctx: click.Context, symbol: str | None) -> None:
    """List all open futures orders."""
    manager, _ = _build_manager(ctx.obj["log_level"])
    try:
        orders = manager.list_open_orders(symbol=symbol)
    except BinanceAPIError as exc:
        click.echo(f"\n  ✗  API Error: {exc}\n", err=True)
        sys.exit(1)

    if not orders:
        click.echo("\n  No open orders found.\n")
        return

    click.echo(f"\n  Open orders ({len(orders)}):")
    for o in orders:
        click.echo(
            f"    • {o['orderId']}  {o['symbol']}  {o['side']}  {o['type']}"
            f"  qty={o['origQty']}  price={o['price']}  status={o['status']}"
        )
    click.echo()


# ── cancel ────────────────────────────────────────────────────────────────────

@cli.command("cancel")
@click.option("--symbol",   required=True, help="Symbol of the order to cancel.")
@click.option("--order-id", required=True, type=int, help="Order ID to cancel.")
@click.pass_context
def cancel_order(ctx: click.Context, symbol: str, order_id: int) -> None:
    """Cancel an open futures order."""
    manager, _ = _build_manager(ctx.obj["log_level"])
    try:
        result = manager.cancel_order(symbol=symbol, order_id=order_id)
        click.echo(f"\n  ✓  Order {order_id} cancelled — status: {result.get('status')}\n")
    except BinanceAPIError as exc:
        click.echo(f"\n  ✗  Cancel failed: {exc}\n", err=True)
        sys.exit(1)


# ── account ───────────────────────────────────────────────────────────────────

@cli.command("account")
@click.option("--json", "as_json", is_flag=True, default=False,
              help="Dump full JSON response.")
@click.pass_context
def account_info(ctx: click.Context, as_json: bool) -> None:
    """Show futures account summary."""
    manager, _ = _build_manager(ctx.obj["log_level"])
    try:
        info = manager.get_account_info()
    except BinanceAPIError as exc:
        click.echo(f"\n  ✗  API Error: {exc}\n", err=True)
        sys.exit(1)

    if as_json:
        click.echo(json.dumps(info, indent=2))
        return

    click.echo("\n  ┌─ ACCOUNT SUMMARY ──────────────────────────")
    click.echo(f"  │  totalWalletBalance   : {info.get('totalWalletBalance')}")
    click.echo(f"  │  totalUnrealizedProfit: {info.get('totalUnrealizedProfit')}")
    click.echo(f"  │  totalMarginBalance   : {info.get('totalMarginBalance')}")
    click.echo(f"  │  availableBalance     : {info.get('availableBalance')}")
    click.echo("  └─────────────────────────────────────────────\n")


# ── entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    cli()
