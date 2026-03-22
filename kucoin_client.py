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

    def list_open_orders(self, symbol: str | None = None) -> list:
        """Fetch all open (unfilled) orders.

        Args:
            symbol: Filter by trading pair. None returns all open orders.

        Returns:
            list of dicts, same schema as get_order().
        """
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
        """Place a stop-limit or stop-market order.

        For stop-market: order executes at market price when stop_price is hit.
        For stop-limit:  order becomes a limit order at `price` when stop_price is hit.

        Args:
            symbol:     Trading pair.
            side:       "buy" or "sell"
            stop_price: Price that triggers the order.
            order_type: "stop_market" or "stop_limit"
            amount:     Order size in base currency.
            price:      Limit price. Required for stop_limit; must be None for stop_market.

        Returns:
            Same schema as place_order().

        Raises:
            ValueError: If price requirements not met.
        """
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
        """Open a futures market order with optional take-profit and/or stop-loss.

        Args:
            symbol:   Futures trading pair, e.g. "BTC/USDT:USDT"
            side:     "buy" (long) or "sell" (short)
            amount:   Number of contracts
            tp_price: Take-profit trigger price (optional)
            sl_price: Stop-loss trigger price (optional)

        Returns:
            Same schema as place_order(), plus "tp_price" and "sl_price" keys.

        Raises:
            NotImplementedError: If called on a spot client.
            ValueError: If neither tp_price nor sl_price is provided.
        """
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
        """Set leverage for a futures symbol.

        Args:
            symbol:   Futures trading pair, e.g. "BTC/USDT:USDT"
            leverage: Leverage multiplier (1–100 depending on exchange limits)

        Returns:
            dict: {"symbol": str, "leverage": int}

        Raises:
            NotImplementedError: If called on a spot client.
        """
        if self._market == "spot":
            raise NotImplementedError("set_leverage() is only available for futures market")
        self._exchange.set_leverage(leverage, symbol)
        return {"symbol": symbol, "leverage": leverage}

    def get_fills(self, symbol: str | None = None, limit: int = 20) -> list:
        """Fetch recent fills (executed trades) with fee details.

        Args:
            symbol: Filter by trading pair. None returns all symbols.
            limit:  Max number of fills to return (default 20).

        Returns:
            list of dicts, newest first:
            {"fill_id", "order_id", "symbol", "side", "amount", "price",
             "cost", "fee", "fee_currency", "timestamp"}
        """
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
        """Fetch historical trades with optional time filter.

        Args:
            symbol: Trading pair filter. None returns all.
            since:  Start timestamp in milliseconds (Unix ms). None = no filter.
            limit:  Max records to return (default 50).

        Returns:
            Same schema as get_fills().
        """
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

        Args:
            symbol: Futures trading pair, e.g. "BTC/USDT:USDT". None = all.

        Returns:
            dict: {"realized_pnl": float, "currency": str}

        Raises:
            NotImplementedError: If called on a spot client.
        """
        if self._market == "spot":
            raise NotImplementedError("get_realized_pnl() is only available for futures market")
        # KuCoin futures income history via fetch_ledger
        # Sum all entries — KuCoin ledger types vary by ccxt version; filtering
        # by unverified type strings causes silent zero results.
        ledger = self._exchange.fetch_ledger(symbol, limit=100)
        pnl = sum(entry["amount"] for entry in ledger)
        currency = ledger[0]["currency"] if ledger else "USDT"
        return {"realized_pnl": round(pnl, 6), "currency": currency}

    def get_account_overview(self) -> dict:
        """Fetch high-level account overview.

        For spot: total equity by asset.
        For futures: equity, unrealized PnL, margin usage, available margin.

        Returns:
            dict with account summary fields.
        """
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
        """Set margin mode for a futures symbol.

        Args:
            symbol: Futures trading pair, e.g. "BTC/USDT:USDT"
            mode:   "isolated" or "cross"

        Returns:
            dict: {"symbol": str, "mode": str}

        Raises:
            NotImplementedError: If called on a spot client.
            ValueError: If mode is not "isolated" or "cross".
        """
        if self._market == "spot":
            raise NotImplementedError("set_margin_mode() is only available for futures market")
        if mode not in ("isolated", "cross"):
            raise ValueError(f"mode must be 'isolated' or 'cross', got: {mode!r}")
        self._exchange.set_margin_mode(mode, symbol)
        return {"symbol": symbol, "mode": mode}
