"""Unit test fixtures — all external I/O is mocked."""
import pytest
from unittest.mock import MagicMock, patch
from config import ExchangeConfig

DEFAULT_RISK_YAML = """
max_position_pct: 20.0
max_open_orders: 10
max_open_positions: 5
symbol_whitelist: []
min_order_usdt: 1.0
max_session_loss_usdt: 500.0
max_consecutive_losses: 5
emergency_close_enabled: true
"""


@pytest.fixture
def mock_ccxt_exchange():
    """A MagicMock that behaves like a ccxt exchange instance."""
    ex = MagicMock()
    ex.fetch_balance.return_value = {
        "USDT": {"free": 1000.0, "used": 0.0, "total": 1000.0},
        "BTC": {"free": 0.1, "used": 0.0, "total": 0.1},
        "info": {}, "free": {}, "used": {}, "total": {}, "debt": {},
    }
    ex.fetch_ticker.return_value = {
        "bid": 84000.0, "ask": 84100.0, "last": 84050.0,
        "baseVolume": 1234.5, "quoteVolume": 103000000.0,
    }
    ex.create_order.return_value = {
        "id": "order_123", "status": "open", "symbol": "BTC/USDT",
        "side": "buy", "amount": 0.001, "price": 84000.0,
    }
    ex.fetch_order.return_value = {
        "id": "order_123", "status": "closed", "symbol": "BTC/USDT",
        "side": "buy", "amount": 0.001, "filled": 0.001,
        "price": 84000.0, "average": 84050.0,
    }
    ex.cancel_order.return_value = {"id": "order_123", "status": "canceled"}
    ex.fetch_open_orders.return_value = []
    ex.fetch_closed_orders.return_value = []
    ex.fetch_positions.return_value = []
    ex.fetch_my_trades.return_value = []
    ex.fetch_ledger.return_value = []
    return ex


@pytest.fixture
def mock_clients(mock_ccxt_exchange, mock_config):
    """A clients dict with mocked spot/futures ExchangeClient instances."""
    from exchange_client import ExchangeClient

    with patch("exchange_client._make_ccxt_exchange", return_value=mock_ccxt_exchange):
        spot = ExchangeClient("kucoin", "spot", mock_config)
        futures = ExchangeClient("kucoin", "futures", mock_config)

    return {
        "spot": spot,
        "futures": futures,
        "stream": MagicMock(),
        "notifier": MagicMock(),
        "risk": MagicMock(),
        "store": MagicMock(),
        "autonomous": MagicMock(),
    }


@pytest.fixture
def tmp_risk_config(tmp_path):
    """Write a temporary risk_config.yaml and return its path."""
    config = tmp_path / "risk_config.yaml"
    config.write_text(DEFAULT_RISK_YAML)
    return str(config)
