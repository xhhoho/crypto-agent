"""KuCoin API client wrapping ccxt for Spot and Futures markets."""

from __future__ import annotations

import warnings

with warnings.catch_warnings():
    warnings.filterwarnings("ignore", message="urllib3 v2 only supports OpenSSL")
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


    def __repr__(self) -> str:
        return f"KuCoinClient(market={self._market}, key={self._key_prefix}***)"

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

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        amount: float,
        price: float | None = None,
        params: dict | None = None,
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

        raw = self._exchange.create_order(symbol, order_type, side, amount, price, params or {})
        return {
            "order_id": raw["id"],
            "status": raw["status"],
            "symbol": raw["symbol"],
            "side": raw["side"],
            "amount": raw["amount"],
            "price": raw.get("price"),  # None for market orders; re-fetch for actual fill price
        }

    def get_order(self, order_id: str, symbol: str) -> dict:
        """Fetch status of a single order.

        Args:
            order_id: Order ID returned by place_order()
            symbol:   Trading pair (required by ccxt for KuCoin)

        Returns:
            dict: {
                "order_id": str,
                "status":   str,    # "open" | "closed" | "canceled"
                "symbol":   str,
                "side":     str,
                "amount":   float,
                "filled":   float,
                "price":    float | None,
                "average":  float | None,  # average fill price
            }
        """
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
        """Fetch recent closed/canceled orders.

        Args:
            symbol: Filter by trading pair. None returns all symbols.
            limit:  Max number of orders to return (default 10).

        Returns:
            list of dicts, newest first. Each dict has same keys as get_order().
        """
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
