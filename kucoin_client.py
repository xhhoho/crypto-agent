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
