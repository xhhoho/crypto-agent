"""Exchange-agnostic REST client — factory pattern selects the ccxt class.

Supports KuCoin, Binance, Bybit, OKX.  Switching exchange requires only a
different ExchangeConfig (set TRADING_EXCHANGE env var in main_agent.py).

Symbol conventions (ccxt unified format):
    Spot:    BASE/QUOTE        e.g. "BTC/USDT"
    Futures: BASE/QUOTE:QUOTE  e.g. "BTC/USDT:USDT"
"""

from __future__ import annotations

import warnings

with warnings.catch_warnings():
    warnings.filterwarnings("ignore", message="urllib3 v2 only supports OpenSSL")
    import ccxt

from config import ExchangeConfig


# ── Factory helpers ────────────────────────────────────────────────────────────

def _build_creds(config: ExchangeConfig, use_futures: bool = False) -> dict:
    """Build a ccxt credentials dict from ExchangeConfig."""
    key = config.futures_api_key if use_futures else config.api_key
    secret = config.futures_api_secret if use_futures else config.api_secret
    passphrase = config.futures_passphrase if use_futures else config.passphrase
    creds: dict = {"apiKey": key, "secret": secret, "enableRateLimit": True}
    if passphrase:
        creds["password"] = passphrase
    return creds


def _make_ccxt_exchange(exchange: str, market: str, config: ExchangeConfig) -> ccxt.Exchange:
    """Instantiate the correct ccxt class for (exchange, market)."""
    exc = exchange.lower()
    if exc == "kucoin":
        if market == "spot":
            return ccxt.kucoin(_build_creds(config, use_futures=False))
        else:
            return ccxt.kucoinfutures(_build_creds(config, use_futures=True))
    elif exc == "binance":
        creds = _build_creds(config)
        if market == "futures":
            creds["options"] = {"defaultType": "future"}
        return ccxt.binance(creds)
    elif exc == "bybit":
        creds = _build_creds(config)
        if market == "futures":
            creds["options"] = {"defaultType": "linear"}
        return ccxt.bybit(creds)
    elif exc == "okx":
        creds = _build_creds(config)
        if market == "futures":
            creds["options"] = {"defaultType": "swap"}
        return ccxt.okx(creds)
    else:
        raise ValueError(f"Unsupported exchange: {exchange!r}. Supported: kucoin, binance, bybit, okx")


# ── Main client class ──────────────────────────────────────────────────────────

class ExchangeClient:
    """Exchange-agnostic REST client wrapping ccxt.

    Args:
        exchange: Exchange name: "kucoin", "binance", "bybit", "okx"
        market:   "spot" or "futures"
        config:   Loaded ExchangeConfig from config.load_exchange_config()
    """

    VALID_MARKETS = {"spot", "futures"}

    def __init__(self, exchange: str, market: str, config: ExchangeConfig) -> None:
        if market not in self.VALID_MARKETS:
            raise ValueError(f"market must be 'spot' or 'futures', got: {market!r}")

        self._exchange_name = exchange.lower()
        self._market = market
        self._key_prefix = (config.futures_api_key if market == "futures" else config.api_key)[:4]
        self._exchange = _make_ccxt_exchange(exchange, market, config)

    def __repr__(self) -> str:
        return f"ExchangeClient(exchange={self._exchange_name}, market={self._market}, key={self._key_prefix}***)"

    # ── Public methods (same interface as legacy KuCoinClient) ─────────────────

    def get_balance(self) -> dict:
        """Fetch account balance, non-zero assets only.

        Returns:
            {"BTC": {"free": float, "used": float, "total": float}, ...}
        """
        raw = self._exchange.fetch_balance()
        METADATA_KEYS = {"info", "free", "used", "total", "debt"}
        return {
            asset: {"free": info["free"], "used": info["used"], "total": info["total"]}
            for asset, info in raw.items()
            if asset not in METADATA_KEYS
            and isinstance(info, dict)
            and info.get("total", 0) > 0
        }

    def get_ticker(self, symbol: str) -> dict:
        """Fetch current ticker for a symbol.

        Returns:
            {"bid": float, "ask": float, "last": float,
             "baseVolume": float|None, "quoteVolume": float|None}
        """
        raw = self._exchange.fetch_ticker(symbol)
        return {
            "bid": raw["bid"],
            "ask": raw["ask"],
            "last": raw["last"],
            "baseVolume": raw.get("baseVolume"),
            "quoteVolume": raw.get("quoteVolume"),
        }

    def get_positions(self) -> list:
        """Fetch open futures positions. Raises NotImplementedError for spot."""
        if self._market == "spot":
            raise NotImplementedError("get_positions() is only available for futures market")
        return self._exchange.fetch_positions()

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        amount: float,
        price: float | None = None,
        params: dict | None = None,
    ) -> dict:
        """Place a buy or sell order."""
        if order_type == "market" and price is not None:
            raise ValueError("price must be None for market orders")
        if order_type == "limit" and price is None:
            raise ValueError("price is required for limit orders")

        raw = self._exchange.create_order(symbol, order_type, side, amount, price, params or {})
        return {
            "order_id": raw["id"],
            "status": raw["status"],
            "symbol": raw["symbol"],
            "side": raw["side"],
            "amount": raw["amount"],
            "price": raw.get("price"),
        }

    def get_order(self, order_id: str, symbol: str) -> dict:
        """Fetch status of a single order."""
        raw = self._exchange.fetch_order(order_id, symbol)
        return {
            "order_id": raw["id"],
            "status": raw["status"],
            "symbol": raw["symbol"],
            "side": raw["side"],
            "amount": raw["amount"],
            "filled": raw["filled"],
            "price": raw.get("price"),
            "average": raw.get("average"),
        }

    def get_order_history(self, symbol: str | None = None, limit: int = 10) -> list:
        """Fetch recent closed/canceled orders."""
        raw = self._exchange.fetch_closed_orders(symbol, limit=max(limit, 10))
        return [
            {
                "order_id": o["id"],
                "status": o["status"],
                "symbol": o["symbol"],
                "side": o["side"],
                "amount": o["amount"],
                "filled": o["filled"],
                "price": o.get("price"),
                "average": o.get("average"),
            }
            for o in raw
        ]

    def cancel_order(self, order_id: str, symbol: str) -> dict:
        """Cancel an open order."""
        self._exchange.cancel_order(order_id, symbol)
        return {"order_id": order_id, "status": "canceled"}

    def list_open_orders(self, symbol: str | None = None) -> list:
        """Fetch all open (unfilled) orders."""
        raw = self._exchange.fetch_open_orders(symbol)
        return [
            {
                "order_id": o["id"],
                "status": o["status"],
                "symbol": o["symbol"],
                "side": o["side"],
                "type": o["type"],
                "amount": o["amount"],
                "filled": o["filled"],
                "price": o.get("price"),
            }
            for o in raw
        ]

    def place_stop_order(
        self,
        symbol: str,
        side: str,
        stop_price: float,
        order_type: str,
        amount: float,
        price: float | None = None,
    ) -> dict:
        """Place a stop-limit or stop-market order."""
        if order_type == "stop_market" and price is not None:
            raise ValueError("price must be None for stop_market orders")
        if order_type == "stop_limit" and price is None:
            raise ValueError("price is required for stop_limit orders")

        params = {"stopPrice": stop_price}
        raw = self._exchange.create_order(symbol, order_type, side, amount, price, params)
        return {
            "order_id": raw["id"],
            "status": raw["status"],
            "symbol": raw["symbol"],
            "side": raw["side"],
            "amount": raw["amount"],
            "price": raw.get("price"),
            "stop_price": stop_price,
        }

    def place_tpsl_order(
        self,
        symbol: str,
        side: str,
        amount: float,
        tp_price: float | None = None,
        sl_price: float | None = None,
    ) -> dict:
        """Open a futures market order with optional take-profit and/or stop-loss."""
        if self._market == "spot":
            raise NotImplementedError("place_tpsl_order() is only available for futures market")
        if tp_price is None and sl_price is None:
            raise ValueError("At least one of tp_price or sl_price must be provided")

        params = {}
        if tp_price is not None:
            params["takeProfitPrice"] = tp_price
        if sl_price is not None:
            params["stopLossPrice"] = sl_price

        raw = self._exchange.create_order(symbol, "market", side, amount, None, params)
        return {
            "order_id": raw["id"],
            "status": raw["status"],
            "symbol": raw["symbol"],
            "side": raw["side"],
            "amount": raw["amount"],
            "price": raw.get("price"),
            "tp_price": tp_price,
            "sl_price": sl_price,
        }

    def set_leverage(self, symbol: str, leverage: int) -> dict:
        """Set leverage for a futures symbol."""
        if self._market == "spot":
            raise NotImplementedError("set_leverage() is only available for futures market")
        self._exchange.set_leverage(leverage, symbol)
        return {"symbol": symbol, "leverage": leverage}

    def get_fills(self, symbol: str | None = None, limit: int = 20) -> list:
        """Fetch recent fills (executed trades) with fee details."""
        raw = self._exchange.fetch_my_trades(symbol, limit=limit)
        return [
            {
                "fill_id": t["id"],
                "order_id": t.get("order"),
                "symbol": t["symbol"],
                "side": t["side"],
                "amount": t["amount"],
                "price": t["price"],
                "cost": t["cost"],
                "fee": t["fee"]["cost"] if t.get("fee") else None,
                "fee_currency": t["fee"]["currency"] if t.get("fee") else None,
                "timestamp": t["datetime"],
            }
            for t in raw
        ]

    def get_trade_history(
        self,
        symbol: str | None = None,
        since: int | None = None,
        limit: int = 50,
    ) -> list:
        """Fetch historical trades with optional time filter."""
        raw = self._exchange.fetch_my_trades(symbol, since=since, limit=limit)
        return [
            {
                "fill_id": t["id"],
                "order_id": t.get("order"),
                "symbol": t["symbol"],
                "side": t["side"],
                "amount": t["amount"],
                "price": t["price"],
                "cost": t["cost"],
                "fee": t["fee"]["cost"] if t.get("fee") else None,
                "fee_currency": t["fee"]["currency"] if t.get("fee") else None,
                "timestamp": t["datetime"],
            }
            for t in raw
        ]

    def get_realized_pnl(self, symbol: str | None = None) -> dict:
        """Fetch realized PnL for futures positions.

        Returns:
            {"realized_pnl": float, "currency": str}

        Raises:
            NotImplementedError: If called on a spot client.
        """
        if self._market == "spot":
            raise NotImplementedError("get_realized_pnl() is only available for futures market")

        if self._exchange_name == "kucoin":
            # KuCoin futures: use fetch_ledger — sum all entries (types vary by ccxt version)
            ledger = self._exchange.fetch_ledger(symbol, limit=100)
            pnl = sum(entry["amount"] for entry in ledger)
            currency = ledger[0]["currency"] if ledger else "USDT"
        elif self._exchange_name == "binance":
            # Binance futures: income history endpoint
            params = {"incomeType": "REALIZED_PNL"}
            if symbol:
                params["symbol"] = symbol.replace("/", "").replace(":USDT", "")
            incomes = self._exchange.fetch_income_history(None, params=params)
            pnl = sum(float(i.get("income", 0)) for i in incomes)
            currency = "USDT"
        else:
            # Bybit / OKX: fetch_ledger with sum
            ledger = self._exchange.fetch_ledger(symbol, limit=100)
            pnl = sum(entry["amount"] for entry in ledger)
            currency = ledger[0]["currency"] if ledger else "USDT"

        return {"realized_pnl": round(pnl, 6), "currency": currency}

    def get_account_overview(self) -> dict:
        """Fetch high-level account overview."""
        balance = self.get_balance()
        if self._market == "spot":
            total_usdt = balance.get("USDT", {}).get("total", 0)
            return {
                "market": "spot",
                "usdt_total": total_usdt,
                "usdt_free": balance.get("USDT", {}).get("free", 0),
                "usdt_used": balance.get("USDT", {}).get("used", 0),
                "asset_count": len(balance),
            }
        else:
            positions = self.get_positions()
            unrealized_pnl = sum(
                float(p.get("unrealizedPnl") or 0) for p in positions
            )
            usdt = balance.get("USDT", {})
            return {
                "market": "futures",
                "usdt_total": usdt.get("total", 0),
                "usdt_free": usdt.get("free", 0),
                "usdt_used": usdt.get("used", 0),
                "unrealized_pnl": round(unrealized_pnl, 4),
                "open_positions": len(positions),
            }

    def set_margin_mode(self, symbol: str, mode: str) -> dict:
        """Set margin mode for a futures symbol."""
        if self._market == "spot":
            raise NotImplementedError("set_margin_mode() is only available for futures market")
        if mode not in ("isolated", "cross"):
            raise ValueError(f"mode must be 'isolated' or 'cross', got: {mode!r}")
        self._exchange.set_margin_mode(mode, symbol)
        return {"symbol": symbol, "mode": mode}


# Backward-compatibility alias
KuCoinClient = ExchangeClient
