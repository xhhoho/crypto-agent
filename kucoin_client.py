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
