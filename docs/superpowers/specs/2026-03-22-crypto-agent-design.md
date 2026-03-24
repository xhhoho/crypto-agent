# Design: KuCoin Trading Agent v1

**Date:** 2026-03-22
**Status:** ARCHIVED — Superseded by v13 multi-exchange architecture. See `exchange_client.py` and `config.py` for current implementation.
**Topic:** Crypto Trading Agent — v1 API Connection & Execution Layer

---

## Problem Statement

Build a Python-based trading agent that connects to KuCoin's API and executes trades programmatically. v1 focuses exclusively on API connectivity and order execution — no strategy logic, no notifications. The goal is a clean, extensible foundation that v2 can build on.

## Scope (v1)

**In scope:**
- KuCoin API authentication (Spot + Futures)
- Query account balance
- Query current positions (futures only)
- Query market price (ticker)
- Place orders (market and limit)
- Cancel orders

**Out of scope (deferred to v2+):**
- Strategy / signal generation
- Notifications (Telegram, Feishu)
- AI / LLM integration
- Backtesting
- Portfolio management UI

## Architecture

```
┌─────────────────────┐
│   KuCoinClient      │  ← Python class wrapping ccxt
│  - get_balance()    │
│  - get_positions()  │
│  - get_ticker()     │
│  - place_order()    │
│  - cancel_order()   │
└─────────────────────┘
         │
         ▼
  ccxt.kucoin (Spot)
  ccxt.kucoinfutures (Futures)
         │
         ▼
    KuCoin API
```

## File Structure

```
crypto-agent/
├── .env                  # API credentials (not committed)
├── .env.example          # Template — see Credentials section
├── .gitignore
├── requirements.txt      # ccxt, python-dotenv
├── config.py             # Load and validate env vars; export typed Config object
├── kucoin_client.py      # KuCoinClient class
└── main.py               # Throwaway smoke-test (<30 lines, not a prod entrypoint)
```

## Technology Stack

- **Python 3.11+**
- **ccxt** — unified crypto exchange API library (`ccxt.kucoin` for Spot, `ccxt.kucoinfutures` for Futures)
- **python-dotenv** — secure credential management

## Key Design Decisions

1. **ccxt over raw KuCoin SDK** — ccxt abstracts Spot and Futures under a unified interface; adding Binance/OKX later is a config change.

2. **Credentials in .env** — API keys never hardcoded. `.env` is gitignored. `KuCoinClient.__repr__` returns `KuCoinClient(market=spot, key=***...)` — keys never appear in logs.

3. **One class, two underlying ccxt instances** — `KuCoinClient(market="spot")` instantiates `ccxt.kucoin`; `KuCoinClient(market="futures")` instantiates `ccxt.kucoinfutures`. The constructor selects the correct ccxt class based on `market`.

4. **Rate limiting always on** — All ccxt instances are created with `enableRateLimit=True`. Auto-delays prevent exchange bans.

5. **Separate credentials for Spot and Futures** — KuCoin issues independent API keys per market. Both sets are configured in `.env`. See Credentials section.

6. **Exception policy** — ccxt errors (`ccxt.AuthenticationError`, `ccxt.InsufficientFunds`, `ccxt.NetworkError`, `ccxt.OrderNotFound`, `ccxt.BadSymbol`, etc.) are propagated as-is. Python builtins (`ValueError`, `NotImplementedError`) are raised only for incorrect caller usage (wrong argument values, calling spot-only methods on futures client, etc.).

7. **No symbol validation** — The client does not validate symbol strings. Callers must use the correct format per market. Wrong format causes ccxt to raise `ccxt.BadSymbol`.

## Credentials

KuCoin issues **separate API keys** for Spot and Futures. `.env.example`:

```env
# Spot API credentials
KUCOIN_API_KEY=your_spot_api_key
KUCOIN_API_SECRET=your_spot_api_secret
KUCOIN_PASSPHRASE=your_spot_passphrase

# Futures API credentials
KUCOIN_FUTURES_API_KEY=your_futures_api_key
KUCOIN_FUTURES_API_SECRET=your_futures_api_secret
KUCOIN_FUTURES_PASSPHRASE=your_futures_passphrase

# Sandbox mode — overwrite the above vars with sandbox credentials when true
KUCOIN_SANDBOX=false
```

`config.py` raises `EnvironmentError("Missing required env var: <VAR_NAME>")` if any of the six credential vars is absent.

When `KUCOIN_SANDBOX=true`, the same six env vars must hold sandbox credentials (obtained separately from KuCoin's developer portal). The client calls `exchange.set_sandbox_mode(True)` on the ccxt instance. For `kucoinfutures`, verify that the sandbox URL resolves correctly; if not, set `exchange.urls['api'] = 'https://api-sandbox-futures.kucoin.com'` explicitly.

## Constructor & Config Wiring

```python
# config.py — exports a typed config object
@dataclass
class Config:
    spot_api_key: str
    spot_api_secret: str
    spot_passphrase: str
    futures_api_key: str
    futures_api_secret: str
    futures_passphrase: str
    sandbox: bool

def load_config() -> Config: ...  # reads .env, raises EnvironmentError if missing

# kucoin_client.py
class KuCoinClient:
    def __init__(self, market: str, config: Config):
        # market: "spot" | "futures"
        # Selects ccxt.kucoin or ccxt.kucoinfutures
        # Sets enableRateLimit=True and sandbox mode per config.sandbox
        ...
```

Typical usage in `main.py`:
```python
config = load_config()
spot = KuCoinClient(market="spot", config=config)
futures = KuCoinClient(market="futures", config=config)
```

## Symbol Format

KuCoin Spot and Futures use **different symbol formats** in ccxt:

| Market  | Format             | Example           |
|---------|--------------------|-------------------|
| Spot    | `BASE/QUOTE`       | `BTC/USDT`        |
| Futures | `BASE/QUOTE:QUOTE` | `BTC/USDT:USDT`   |

The client does not validate or normalise symbols. Callers must use the correct format. Wrong format → ccxt raises `ccxt.BadSymbol`.

## Interface

```python
# Balance — non-zero assets only
client.get_balance()
# → {"BTC": {"free": 0.5, "used": 0.1, "total": 0.6}, "USDT": {...}}

# Ticker — ccxt standard unified ticker keys
client.get_ticker("BTC/USDT")         # spot
client.get_ticker("BTC/USDT:USDT")   # futures
# → {"bid": float, "ask": float, "last": float, "baseVolume": float, "quoteVolume": float}

# Positions — futures only; returns [] when no open positions
client.get_positions()
# → [] | [{"symbol": "BTC/USDT:USDT", "side": "long", "contracts": 0.01, ...}]
# Raises NotImplementedError on spot client

# Place order
client.place_order(
    symbol="BTC/USDT",
    side="buy",                        # "buy" | "sell"
    order_type="limit",                # "limit" | "market"
    amount=0.001,
    price: float | None = None         # Required for limit; must be None (or omitted) for market
)
# → {
#     "order_id": "abc123",
#     "status": "open",       # or "closed" for filled market orders
#     "symbol": "BTC/USDT",
#     "side": "buy",
#     "amount": 0.001,
#     "price": 60000.0        # None for market orders (fill price not guaranteed at placement)
#   }
# Raises ValueError if price is not None for a market order

# Cancel order
client.cancel_order(order_id="abc123", symbol="BTC/USDT")
# → {"order_id": "abc123", "status": "canceled"}
# Raises ccxt.OrderNotFound or ccxt.InvalidOrder if order is already filled or canceled
```

## Error Handling

| Scenario | Exception |
|----------|-----------|
| Invalid credentials | `ccxt.AuthenticationError` |
| Insufficient balance | `ccxt.InsufficientFunds` |
| Network error | `ccxt.NetworkError` |
| Rate limit hit (unexpected) | `ccxt.RateLimitExceeded` |
| Wrong symbol format | `ccxt.BadSymbol` |
| Cancel filled/canceled order | `ccxt.OrderNotFound` or `ccxt.InvalidOrder` |
| `get_positions()` on spot client | `NotImplementedError` |
| `price` passed with market order | `ValueError` |

## Testing

**v1 has no formal test suite.** `main.py` is the only verification artifact: a throwaway smoke-test script (< 30 lines) that authenticates, queries balance, queries a ticker, places a minimal order, and cancels it. Integration tests with pytest are deferred to v2.

Smoke tests run against KuCoin's **sandbox environment**. Set `KUCOIN_SANDBOX=true` and populate `.env` with sandbox credentials before running.

## Success Criteria (v1)

- [ ] Authenticates to KuCoin Spot (`ccxt.kucoin`) and Futures (`ccxt.kucoinfutures`) in sandbox
- [ ] `get_balance()` returns non-zero assets only
- [ ] `get_ticker()` returns `bid`, `ask`, `last`, `baseVolume`, `quoteVolume`
- [ ] `get_positions()` returns `[]` when no positions; raises `NotImplementedError` on spot
- [ ] `place_order()` places limit and market orders; raises `ValueError` for wrong `price` usage
- [ ] `cancel_order()` cancels open order; propagates ccxt error on already-filled/canceled
- [ ] Credentials never appear in code, logs, or `repr()`
- [ ] `enableRateLimit=True` on all ccxt instances
- [ ] All public methods have docstrings

## Reviewer Concerns (unresolved after 3 review iterations)

These are lower-severity items the implementer should address during coding:

1. `KuCoinClient(market="invalid")` — should raise `ValueError("market must be 'spot' or 'futures'")`
2. `place_order(order_type="limit", price=None)` — should raise `ValueError("price is required for limit orders")`
3. `get_ticker()` — ccxt returns the full unified ticker dict; the interface snippet shows a subset. Implementer should document which fields are guaranteed vs. passthrough.
4. `get_balance()` on empty account — returns `{}`
5. `KUCOIN_SANDBOX` parsing — any value other than `"true"` (case-insensitive) is `False`; absence defaults to `False`
6. `cancel_order` error table — add `ccxt.InvalidOrder` alongside `ccxt.OrderNotFound`
7. `place_order` market fill price — `price` in return dict is always `None` at placement; caller must re-fetch order to get actual fill price

---

## v2 Preview

Once v1 is stable, the next layer is the **Strategy Layer** — a separate module that calls `KuCoinClient` and emits BUY/SELL/HOLD signals based on technical indicators (RSI, MA crossover). The client itself does not change.
