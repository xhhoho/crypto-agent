# KuCoin Trading Agent v1 Implementation Plan

> **Status:** ARCHIVED — Superseded by v13 multi-exchange architecture. See `exchange_client.py`, `config.py`, and `main_agent.py` for current implementation.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python client that authenticates to KuCoin (Spot + Futures) via ccxt and can query balances, tickers, positions, place orders, and cancel orders.

**Architecture:** Single `KuCoinClient` class wrapping ccxt — `ccxt.kucoin` for Spot, `ccxt.kucoinfutures` for Futures. Credentials loaded from `.env` via a typed `Config` dataclass. No tests in v1; verification via `main.py` smoke-test against KuCoin sandbox.

**Tech Stack:** Python 3.11+, ccxt 4.x, python-dotenv

**Spec:** `docs/superpowers/specs/2026-03-22-kucoin-trading-agent-design.md`

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `.gitignore` | Create | Exclude `.env`, `__pycache__`, `.pyc` |
| `.env.example` | Create | Credential template (6 vars + KUCOIN_SANDBOX) |
| `requirements.txt` | Create | ccxt, python-dotenv |
| `config.py` | Create | Load + validate env vars → typed `Config` dataclass |
| `kucoin_client.py` | Create | `KuCoinClient` class with all 5 public methods |
| `main.py` | Create | Smoke-test: auth → balance → ticker → order → cancel |

---

## Task 1: Project Scaffold

**Files:**
- Create: `.gitignore`
- Create: `.env.example`
- Create: `requirements.txt`

- [ ] **Step 1: Create `.gitignore`**

```
.env
__pycache__/
*.pyc
*.pyo
.DS_Store
```

- [ ] **Step 2: Create `.env.example`**

```env
# Spot API credentials (from KuCoin → API Management → Spot)
KUCOIN_API_KEY=your_spot_api_key
KUCOIN_API_SECRET=your_spot_api_secret
KUCOIN_PASSPHRASE=your_spot_passphrase

# Futures API credentials (from KuCoin → API Management → Futures)
KUCOIN_FUTURES_API_KEY=your_futures_api_key
KUCOIN_FUTURES_API_SECRET=your_futures_api_secret
KUCOIN_FUTURES_PASSPHRASE=your_futures_passphrase

# Sandbox mode: set to "true" to use sandbox credentials
# When true, the above vars must hold SANDBOX credentials (separate from live)
KUCOIN_SANDBOX=false
```

- [ ] **Step 3: Create `requirements.txt`**

```
ccxt>=4.0.0
python-dotenv>=1.0.0
```

- [ ] **Step 4: Create `.env` from template and fill in sandbox credentials**

```bash
cp .env.example .env
# Edit .env — fill in KuCoin sandbox credentials
# Get sandbox keys at: https://sandbox.kucoin.com → API Management
# Set KUCOIN_SANDBOX=true
```

- [ ] **Step 5: Install dependencies**

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Expected: `Successfully installed ccxt-4.x.x python-dotenv-1.x.x`

- [ ] **Step 6: Verify ccxt can see KuCoin exchanges**

```bash
python -c "import ccxt; print('kucoin' in ccxt.exchanges, 'kucoinfutures' in ccxt.exchanges)"
```

Expected: `True True`

- [ ] **Step 7: Commit**

```bash
git init
git add .gitignore .env.example requirements.txt
git commit -m "feat: project scaffold — gitignore, env template, requirements"
```

---

## Task 2: Config Loader (`config.py`)

**Files:**
- Create: `config.py`

- [ ] **Step 1: Write `config.py`**

```python
"""Load and validate KuCoin API credentials from environment variables."""

from dataclasses import dataclass
from dotenv import load_dotenv
import os

load_dotenv()

REQUIRED_VARS = [
    "KUCOIN_API_KEY",
    "KUCOIN_API_SECRET",
    "KUCOIN_PASSPHRASE",
    "KUCOIN_FUTURES_API_KEY",
    "KUCOIN_FUTURES_API_SECRET",
    "KUCOIN_FUTURES_PASSPHRASE",
]


@dataclass
class Config:
    spot_api_key: str
    spot_api_secret: str
    spot_passphrase: str
    futures_api_key: str
    futures_api_secret: str
    futures_passphrase: str
    sandbox: bool


def load_config() -> Config:
    """Load and validate credentials from .env.

    Raises:
        EnvironmentError: If any required credential var is missing.

    Returns:
        Config: Typed config object with all credentials.
    """
    for var in REQUIRED_VARS:
        if not os.getenv(var):
            raise EnvironmentError(f"Missing required env var: {var}")

    sandbox_raw = os.getenv("KUCOIN_SANDBOX", "false")
    sandbox = sandbox_raw.strip().lower() == "true"

    return Config(
        spot_api_key=os.environ["KUCOIN_API_KEY"],
        spot_api_secret=os.environ["KUCOIN_API_SECRET"],
        spot_passphrase=os.environ["KUCOIN_PASSPHRASE"],
        futures_api_key=os.environ["KUCOIN_FUTURES_API_KEY"],
        futures_api_secret=os.environ["KUCOIN_FUTURES_API_SECRET"],
        futures_passphrase=os.environ["KUCOIN_FUTURES_PASSPHRASE"],
        sandbox=sandbox,
    )
```

- [ ] **Step 2: Verify config loads without error**

```bash
python -c "from config import load_config; c = load_config(); print('sandbox:', c.sandbox)"
```

Expected: `sandbox: True` (assuming `.env` has `KUCOIN_SANDBOX=true`)

- [ ] **Step 3: Verify missing var raises EnvironmentError**

```bash
python -c "
import os; os.environ.pop('KUCOIN_API_KEY', None)
from config import load_config
try:
    load_config()
except EnvironmentError as e:
    print('OK:', e)
"
```

Expected: `OK: Missing required env var: KUCOIN_API_KEY`

- [ ] **Step 4: Commit**

```bash
git add config.py
git commit -m "feat: config loader with env validation and typed Config dataclass"
```

---

## Task 3: KuCoin Client — Constructor + `__repr__` (`kucoin_client.py`)

**Files:**
- Create: `kucoin_client.py`

- [ ] **Step 1: Write the class skeleton with constructor**

```python
"""KuCoin API client wrapping ccxt for Spot and Futures markets."""

import ccxt
from config import Config


class KuCoinClient:
    """Wraps ccxt.kucoin (Spot) and ccxt.kucoinfutures (Futures).

    Symbol format:
        Spot:    BASE/QUOTE        e.g. "BTC/USDT"
        Futures: BASE/QUOTE:QUOTE  e.g. "BTC/USDT:USDT"

    Args:
        market: "spot" or "futures"
        config: Loaded Config object from config.load_config()

    Raises:
        ValueError: If market is not "spot" or "futures".
    """

    VALID_MARKETS = {"spot", "futures"}

    def __init__(self, market: str, config: Config) -> None:
        if market not in self.VALID_MARKETS:
            raise ValueError(f"market must be 'spot' or 'futures', got: {market!r}")

        self._market = market
        self._key_prefix = config.spot_api_key[:4] if market == "spot" else config.futures_api_key[:4]

        if market == "spot":
            self._exchange = ccxt.kucoin({
                "apiKey": config.spot_api_key,
                "secret": config.spot_api_secret,
                "password": config.spot_passphrase,
                "enableRateLimit": True,
            })
        else:
            self._exchange = ccxt.kucoinfutures({
                "apiKey": config.futures_api_key,
                "secret": config.futures_api_secret,
                "password": config.futures_passphrase,
                "enableRateLimit": True,
            })

        if config.sandbox:
            self._exchange.set_sandbox_mode(True)
            # kucoinfutures sandbox may need explicit URL override
            if market == "futures":
                self._exchange.urls["api"] = "https://api-sandbox-futures.kucoin.com"

    def __repr__(self) -> str:
        return f"KuCoinClient(market={self._market}, key={self._key_prefix}***)"
```

- [ ] **Step 2: Verify constructor and repr**

```bash
python -c "
from config import load_config
from kucoin_client import KuCoinClient
cfg = load_config()
spot = KuCoinClient('spot', cfg)
print(repr(spot))
futures = KuCoinClient('futures', cfg)
print(repr(futures))
"
```

Expected (keys will differ):
```
KuCoinClient(market=spot, key=abc1***)
KuCoinClient(market=futures, key=def2***)
```

- [ ] **Step 3: Verify invalid market raises ValueError**

```bash
python -c "
from config import load_config
from kucoin_client import KuCoinClient
cfg = load_config()
try:
    KuCoinClient('perpetual', cfg)
except ValueError as e:
    print('OK:', e)
"
```

Expected: `OK: market must be 'spot' or 'futures', got: 'perpetual'`

- [ ] **Step 4: Commit**

```bash
git add kucoin_client.py
git commit -m "feat: KuCoinClient constructor with ccxt wiring, sandbox support, repr"
```

---

## Task 4: `get_balance()` and `get_ticker()`

**Files:**
- Modify: `kucoin_client.py`

- [ ] **Step 1: Add `get_balance()` to `KuCoinClient`**

```python
def get_balance(self) -> dict:
    """Fetch account balance.

    Returns:
        dict: Non-zero assets only.
              Format: {"BTC": {"free": float, "used": float, "total": float}, ...}
              Returns {} if no assets held.

    Raises:
        ccxt.AuthenticationError: If credentials are invalid.
        ccxt.NetworkError: On connectivity issues.
    """
    raw = self._exchange.fetch_balance()
    # raw is a ccxt unified balance dict. Top-level keys are asset symbols plus
    # metadata keys ("info", "free", "used", "total", "debt"). Each asset key
    # maps to {"free": float, "used": float, "total": float}.
    METADATA_KEYS = {"info", "free", "used", "total", "debt"}
    return {
        asset: {"free": info["free"], "used": info["used"], "total": info["total"]}
        for asset, info in raw.items()
        if asset not in METADATA_KEYS
        and isinstance(info, dict)
        and info.get("total", 0) > 0
    }
```

- [ ] **Step 2: Add `get_ticker()` to `KuCoinClient`**

```python
def get_ticker(self, symbol: str) -> dict:
    """Fetch current ticker for a symbol.

    Args:
        symbol: Trading pair in ccxt format.
                Spot: "BTC/USDT" | Futures: "BTC/USDT:USDT"

    Returns:
        dict: Subset of ccxt unified ticker.
              {"bid": float, "ask": float, "last": float,
               "baseVolume": float | None, "quoteVolume": float | None}
              Volume fields may be None on low-liquidity pairs.

    Raises:
        ccxt.BadSymbol: If symbol format is incorrect.
        ccxt.NetworkError: On connectivity issues.
    """
    raw = self._exchange.fetch_ticker(symbol)
    return {
        "bid": raw["bid"],
        "ask": raw["ask"],
        "last": raw["last"],
        "baseVolume": raw.get("baseVolume"),
        "quoteVolume": raw.get("quoteVolume"),
    }
```

- [ ] **Step 3: Verify against sandbox**

```bash
python -c "
from config import load_config
from kucoin_client import KuCoinClient
cfg = load_config()
spot = KuCoinClient('spot', cfg)
print('Balance:', spot.get_balance())
print('Ticker:', spot.get_ticker('BTC/USDT'))
"
```

Expected: Balance shows USDT (sandbox usually pre-funds accounts). Ticker shows bid/ask/last numbers.

- [ ] **Step 4: Commit**

```bash
git add kucoin_client.py
git commit -m "feat: add get_balance() and get_ticker() to KuCoinClient"
```

---

## Task 5: `get_positions()`

**Files:**
- Modify: `kucoin_client.py`

- [ ] **Step 1: Add `get_positions()` to `KuCoinClient`**

```python
def get_positions(self) -> list:
    """Fetch open futures positions.

    Returns:
        list: Open positions. Empty list if none.
              Each item is a ccxt position dict with keys:
              symbol, side, contracts, entryPrice, unrealizedPnl, etc.

    Raises:
        NotImplementedError: If called on a spot client.
        ccxt.NetworkError: On connectivity issues.
    """
    if self._market == "spot":
        raise NotImplementedError("get_positions() is only available for futures market")
    return self._exchange.fetch_positions()
```

- [ ] **Step 2: Verify on futures client**

```bash
python -c "
from config import load_config
from kucoin_client import KuCoinClient
cfg = load_config()
futures = KuCoinClient('futures', cfg)
print('Positions:', futures.get_positions())
"
```

Expected: `Positions: []` (no open positions in fresh sandbox)

- [ ] **Step 3: Verify raises on spot client**

```bash
python -c "
from config import load_config
from kucoin_client import KuCoinClient
cfg = load_config()
spot = KuCoinClient('spot', cfg)
try:
    spot.get_positions()
except NotImplementedError as e:
    print('OK:', e)
"
```

Expected: `OK: get_positions() is only available for futures market`

- [ ] **Step 4: Commit**

```bash
git add kucoin_client.py
git commit -m "feat: add get_positions() — futures only, raises NotImplementedError on spot"
```

---

## Task 6: `place_order()` and `cancel_order()`

**Files:**
- Modify: `kucoin_client.py`

- [ ] **Step 1: Add `place_order()` to `KuCoinClient`**

```python
def place_order(
    self,
    symbol: str,
    side: str,
    order_type: str,
    amount: float,
    price: float | None = None,
) -> dict:
    """Place a buy or sell order.

    Args:
        symbol:     Trading pair. Spot: "BTC/USDT" | Futures: "BTC/USDT:USDT"
        side:       "buy" or "sell"
        order_type: "limit" or "market"
        amount:     Order size in base currency units
        price:      Limit price. Required for limit orders.
                    Must be None (or omitted) for market orders.

    Returns:
        dict: {
            "order_id": str,
            "status":   str,    # "open" | "closed" | "canceled"
            "symbol":   str,
            "side":     str,
            "amount":   float,
            "price":    float | None  # None for market orders at placement time
        }

    Raises:
        ValueError: If price is not None for a market order.
        ValueError: If price is None for a limit order.
        ccxt.InsufficientFunds: If account balance too low.
        ccxt.BadSymbol: If symbol format is incorrect.
    """
    if order_type == "market" and price is not None:
        raise ValueError("price must be None for market orders")
    if order_type == "limit" and price is None:
        raise ValueError("price is required for limit orders")

    raw = self._exchange.create_order(symbol, order_type, side, amount, price)
    return {
        "order_id": raw["id"],
        "status": raw["status"],
        "symbol": raw["symbol"],
        "side": raw["side"],
        "amount": raw["amount"],
        "price": raw.get("price"),  # None for market orders; re-fetch for actual fill price
    }
```

- [ ] **Step 2: Add `cancel_order()` to `KuCoinClient`**

```python
def cancel_order(self, order_id: str, symbol: str) -> dict:
    """Cancel an open order.

    Args:
        order_id: Order ID returned by place_order()
        symbol:   Trading pair (required by ccxt for KuCoin)

    Returns:
        dict: {"order_id": str, "status": "canceled"}

    Raises:
        ccxt.OrderNotFound:  If order ID does not exist.
        ccxt.InvalidOrder:   If order is already filled or canceled.
        ccxt.NetworkError:   On connectivity issues.
    """
    self._exchange.cancel_order(order_id, symbol)
    return {"order_id": order_id, "status": "canceled"}
```

- [ ] **Step 3: Verify ValueError guards work**

```bash
python -c "
from config import load_config
from kucoin_client import KuCoinClient
cfg = load_config()
spot = KuCoinClient('spot', cfg)

try:
    spot.place_order('BTC/USDT', 'buy', 'market', 0.001, price=50000)
except ValueError as e:
    print('market+price guard OK:', e)

try:
    spot.place_order('BTC/USDT', 'buy', 'limit', 0.001, price=None)
except ValueError as e:
    print('limit+no-price guard OK:', e)
"
```

Expected:
```
market+price guard OK: price must be None for market orders
limit+no-price guard OK: price is required for limit orders
```

- [ ] **Step 4: Commit**

```bash
git add kucoin_client.py
git commit -m "feat: add place_order() and cancel_order() with argument validation"
```

---

## Task 7: Smoke Test (`main.py`)

**Files:**
- Create: `main.py`

- [ ] **Step 1: Write `main.py`**

```python
"""Smoke test: authenticate → balance → ticker → place limit order → cancel it.

Run against KuCoin sandbox only (KUCOIN_SANDBOX=true in .env).
This script is a throwaway verification artifact, not a production entrypoint.
"""

from config import load_config
from kucoin_client import KuCoinClient


def main():
    cfg = load_config()
    print(f"Sandbox mode: {cfg.sandbox}")
    assert cfg.sandbox, "Run smoke test in sandbox only! Set KUCOIN_SANDBOX=true"

    # --- Spot client ---
    spot = KuCoinClient("spot", cfg)
    print(f"\n{repr(spot)}")

    balance = spot.get_balance()
    print(f"Spot balance: {balance}")

    ticker = spot.get_ticker("BTC/USDT")
    print(f"BTC/USDT ticker: bid={ticker['bid']} ask={ticker['ask']} last={ticker['last']}")

    # Place a limit buy far below market (won't fill, safe to cancel)
    limit_price = round(ticker["last"] * 0.5, 2)
    order = spot.place_order("BTC/USDT", "buy", "limit", 0.0001, price=limit_price)
    print(f"Placed order: {order}")

    cancelled = spot.cancel_order(order["order_id"], "BTC/USDT")
    print(f"Cancelled: {cancelled}")

    # --- Futures client ---
    futures = KuCoinClient("futures", cfg)
    print(f"\n{repr(futures)}")

    fut_ticker = futures.get_ticker("BTC/USDT:USDT")
    print(f"BTC/USDT:USDT ticker: last={fut_ticker['last']}")

    positions = futures.get_positions()
    print(f"Open positions: {positions}")

    print("\n✓ Smoke test passed")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run the smoke test**

```bash
python main.py
```

Expected output (values will vary):
```
Sandbox mode: True

KuCoinClient(market=spot, key=abc1***)
Spot balance: {'USDT': {'free': 10000.0, 'used': 0.0, 'total': 10000.0}}
BTC/USDT ticker: bid=84123.4 ask=84130.1 last=84126.7
Placed order: {'order_id': 'vs93...', 'status': 'open', 'symbol': 'BTC/USDT', 'side': 'buy', 'amount': 0.0001, 'price': 42063.35}
Cancelled: {'order_id': 'vs93...', 'status': 'canceled'}

KuCoinClient(market=futures, key=def2***)
BTC/USDT:USDT ticker: last=84130.0
Open positions: []

✓ Smoke test passed
```

- [ ] **Step 3: Commit**

```bash
git add main.py
git commit -m "feat: smoke test — auth, balance, ticker, place+cancel order, futures positions"
```

---

## Task 8: Final Verification Checklist

- [ ] **Run full smoke test one more time cleanly**

```bash
python main.py
```

- [ ] **Confirm no credentials in output**

Scan stdout for API key/secret/passphrase strings. None should appear.

- [ ] **Confirm `.env` is not tracked**

```bash
git status
```

`.env` must not appear as tracked. Only `.env.example` should be tracked.

- [ ] **Final commit with version tag**

```bash
git add -A
git commit -m "chore: v1 complete — KuCoin client with spot+futures auth, balance, ticker, orders"
git tag v1.0.0
```

---

## Reviewer Concerns to Address During Implementation

Taken from the spec — handle these during coding:

1. `KuCoinClient(market="invalid")` → `ValueError` ✅ handled in Task 3
2. `place_order(order_type="limit", price=None)` → `ValueError` ✅ handled in Task 6
3. `get_ticker()` returns full ccxt dict; snippet shows subset ✅ documented in Task 4
4. `get_balance()` on empty account → `{}` ✅ comprehension produces `{}` naturally
5. `KUCOIN_SANDBOX` parsing: any non-`"true"` value → `False` ✅ handled in Task 2
6. `cancel_order` raises `ccxt.OrderNotFound` or `ccxt.InvalidOrder` ✅ documented in Task 6
7. Market order `price` in return is always `None` at placement ✅ noted in docstring, Task 6
