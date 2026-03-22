"""Load and validate exchange API credentials from environment variables."""

from dataclasses import dataclass, field
from dotenv import load_dotenv
import os

load_dotenv()

# Exchanges that require a passphrase
PASSPHRASE_EXCHANGES = {"kucoin", "okx"}

# Exchanges that use separate futures API keys (KuCoin only — others share one key)
SPLIT_FUTURES_EXCHANGES = {"kucoin"}


@dataclass
class ExchangeConfig:
    """Credentials and metadata for one exchange instance."""

    exchange: str
    api_key: str
    api_secret: str
    passphrase: str = ""
    # KuCoin uses separate credentials for its futures subaccount
    futures_api_key: str = ""
    futures_api_secret: str = ""
    futures_passphrase: str = ""

    def __post_init__(self) -> None:
        # For exchanges without a split futures account, reuse spot credentials
        if not self.futures_api_key:
            self.futures_api_key = self.api_key
        if not self.futures_api_secret:
            self.futures_api_secret = self.api_secret
        if not self.futures_passphrase:
            self.futures_passphrase = self.passphrase


# Legacy alias — keeps older imports working (e.g. tests that import Config)
Config = ExchangeConfig


def load_exchange_config(exchange: str = "kucoin") -> ExchangeConfig:
    """Load and validate credentials for the given exchange from .env.

    Env var pattern:
        {EXCHANGE}_API_KEY          (required)
        {EXCHANGE}_API_SECRET       (required)
        {EXCHANGE}_PASSPHRASE       (required for kucoin/okx)
        {EXCHANGE}_FUTURES_API_KEY  (optional; KuCoin only — falls back to spot key)
        {EXCHANGE}_FUTURES_API_SECRET
        {EXCHANGE}_FUTURES_PASSPHRASE

    Raises:
        EnvironmentError: If required vars are missing.
    """
    exc = exchange.upper()
    api_key = os.getenv(f"{exc}_API_KEY", "")
    api_secret = os.getenv(f"{exc}_API_SECRET", "")
    passphrase = os.getenv(f"{exc}_PASSPHRASE", "")

    if not api_key:
        raise EnvironmentError(f"Missing required env var: {exc}_API_KEY")
    if not api_secret:
        raise EnvironmentError(f"Missing required env var: {exc}_API_SECRET")
    if exchange.lower() in PASSPHRASE_EXCHANGES and not passphrase:
        raise EnvironmentError(f"Missing required env var: {exc}_PASSPHRASE")

    # Futures-specific credentials (only meaningful for KuCoin)
    futures_api_key = os.getenv(f"{exc}_FUTURES_API_KEY", "")
    futures_api_secret = os.getenv(f"{exc}_FUTURES_API_SECRET", "")
    futures_passphrase = os.getenv(f"{exc}_FUTURES_PASSPHRASE", "")

    return ExchangeConfig(
        exchange=exchange.lower(),
        api_key=api_key,
        api_secret=api_secret,
        passphrase=passphrase,
        futures_api_key=futures_api_key,
        futures_api_secret=futures_api_secret,
        futures_passphrase=futures_passphrase,
    )


# Legacy loader — kept for backward compatibility
def load_config() -> ExchangeConfig:
    """Load KuCoin credentials (backward-compatible alias)."""
    return load_exchange_config("kucoin")
