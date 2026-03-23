"""Integration test fixtures — real API, real network."""
import pytest
from config import load_exchange_config
from exchange_client import ExchangeClient
from exchange_stream import ExchangeStream


@pytest.fixture(scope="session")
def live_config():
    try:
        return load_exchange_config("kucoin")
    except EnvironmentError:
        pytest.skip("No API keys configured")


@pytest.fixture(scope="session")
def live_spot(live_config):
    return ExchangeClient("kucoin", "spot", live_config)


@pytest.fixture(scope="session")
def live_futures(live_config):
    return ExchangeClient("kucoin", "futures", live_config)


@pytest.fixture
def live_stream(live_config):
    stream = ExchangeStream("kucoin", live_config)
    stream.start()
    yield stream
    stream.stop()
