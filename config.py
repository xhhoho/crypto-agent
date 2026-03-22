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
