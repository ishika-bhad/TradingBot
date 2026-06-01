# Binance Futures Testnet Trading Bot

A clean, structured Python CLI application for placing and managing orders on the **Binance USDT-M Futures Testnet**.  
Credentials are loaded automatically from a `.env` file — no flags needed at runtime.

---

## Project Structure

```
trading_bot/
├── bot/
│   ├── __init__.py
│   ├── config.py          # .env loader — single source of truth for settings
│   ├── client.py          # Binance REST client (HMAC signing, retries, error handling)
│   ├── orders.py          # Order management + pretty-printed summaries/responses
│   ├── validators.py      # Input validation (symbol, side, qty, price, stop price)
│   └── logging_config.py  # Rotating file + console logging setup
├── logs/
│   └── trading_bot.log    # Written at runtime (git-ignored)
├── cli.py                 # Click CLI entry point
├── .env                   # Your real credentials — NEVER commit (git-ignored)
├── .env.example           # Safe template to commit
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Setup

### 1. Get Testnet Credentials

1. Visit [https://testnet.binancefuture.com](https://testnet.binancefuture.com)
2. Log in with your GitHub account
3. Go to **API Key** → **Generate Key**
4. Copy the **API Key** and **Secret Key** (shown once only)

### 2. Clone & Install

```bash
git clone https://github.com/<your-username>/trading_bot.git
cd trading_bot
pip install -r requirements.txt
```

### 3. Configure `.env`

```bash
cp .env.example .env
```

Open `.env` and fill in your credentials:

```dotenv
BINANCE_API_KEY=abc123...          # ← your real testnet key
BINANCE_API_SECRET=xyz789...       # ← your real testnet secret
BINANCE_BASE_URL=https://testnet.binancefuture.com
LOG_LEVEL=INFO
```

> `.env` is listed in `.gitignore` and will never be committed.  
> The app reads it automatically on every run — no need to export environment variables manually.

---

## Usage

### Place a MARKET Order

```bash
python cli.py order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
```

Output:

```
  ┌─ ORDER REQUEST ─────────────────────────────
  │  symbol             : BTCUSDT
  │  side               : BUY
  │  type               : MARKET
  │  quantity           : 0.001
  └─────────────────────────────────────────────

  ┌─ ORDER RESPONSE ────────────────────────────
  │  orderId            : 3865923640
  │  symbol             : BTCUSDT
  │  side               : BUY
  │  type               : MARKET
  │  status             : FILLED
  │  origQty            : 0.001
  │  executedQty        : 0.001
  │  avgPrice           : 67425.50
  └─────────────────────────────────────────────
  ✓  Order placed successfully!
```

### Place a LIMIT Order

```bash
python cli.py order --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.001 --price 70000

# With IOC time-in-force
python cli.py order --symbol BTCUSDT --side BUY --type LIMIT \
  --quantity 0.001 --price 65000 --tif IOC
```

### Place a Stop-Limit Order (Bonus)

```bash
# Sell at 64,000 when price drops to 64,500
python cli.py order \
  --symbol BTCUSDT --side SELL --type STOP \
  --quantity 0.001 --price 64000 --stop-price 64500
```

### List Open Orders

```bash
python cli.py open-orders                     # all symbols
python cli.py open-orders --symbol BTCUSDT    # filtered
```

### Cancel an Order

```bash
python cli.py cancel --symbol BTCUSDT --order-id 3865923640
```

### Account Summary

```bash
python cli.py account           # human-readable
python cli.py account --json    # full JSON dump
```

### Verbose / Debug Mode

```bash
python cli.py --log-level DEBUG order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
```

---

## Log Files

Written to `logs/trading_bot.log` (rotating, max 5 MB × 3 backups).

| Level   | What is logged                                                    |
| ------- | ----------------------------------------------------------------- |
| DEBUG   | Full HTTP request params (signature redacted) + raw response body |
| INFO    | Order submission, placement confirmation, account fetches         |
| WARNING | Price supplied for MARKET order; validation failures              |
| ERROR   | API errors (Binance codes), network failures                      |

---

## Error Handling

| Scenario                                          | Behaviour                                      |
| ------------------------------------------------- | ---------------------------------------------- |
| Missing/placeholder `.env` values                 | `ConfigError` printed; exit 1                  |
| Invalid symbol / side / order type                | `ValidationError` before any API call          |
| Missing price for LIMIT order                     | `ValidationError` before any API call          |
| Binance API error (e.g. -2010 insufficient funds) | Error code + message printed and logged        |
| Network failure / timeout                         | Retried up to 3× then `BinanceAPIError` raised |

---

## Assumptions

1. **Testnet only** — `BINANCE_BASE_URL` defaults to `https://testnet.binancefuture.com`.
2. **USDT-M Futures** — all endpoints target `/fapi/v1` (USD-M perpetuals).
3. **One-Way position mode** — default on testnet; for Hedge mode add `positionSide=LONG/SHORT`.
4. **Quantity precision** — you are responsible for respecting the symbol's `LOT_SIZE` filter.

---

## Dependencies

| Package         | Purpose                        |
| --------------- | ------------------------------ |
| `requests`      | HTTP client with retry support |
| `click`         | CLI framework                  |
| `urllib3`       | Retry adapter for requests     |
| `python-dotenv` | `.env` file loading            |
