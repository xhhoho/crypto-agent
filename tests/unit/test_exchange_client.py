"""Unit tests for exchange_client.py — ExchangeClient factory pattern."""
import pytest
from unittest.mock import patch, MagicMock

from exchange_client import ExchangeClient, _make_ccxt_exchange
from config import ExchangeConfig


# ── Local fixtures ─────────────────────────────────────────────────────────────

@pytest.fixture
def cfg():
    """ExchangeConfig with fake credentials — never hits a real exchange."""
    return ExchangeConfig(
        exchange="kucoin",
        api_key="test_key",
        api_secret="test_secret",
        passphrase="test_pass",
        futures_api_key="test_fkey",
        futures_api_secret="test_fsecret",
        futures_passphrase="test_fpass",
    )


@pytest.fixture
def mock_ex():
    """MagicMock that behaves like a ccxt exchange instance with preset return values."""
    ex = MagicMock()
    ex.fetch_balance.return_value = {
        "USDT": {"free": 1000.0, "used": 50.0, "total": 1050.0},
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
def client(cfg, mock_ex):
    """Spot ExchangeClient with mocked ccxt backend."""
    with patch("exchange_client._make_ccxt_exchange", return_value=mock_ex):
        return ExchangeClient("kucoin", "spot", cfg)


@pytest.fixture
def futures_client(cfg, mock_ex):
    """Futures ExchangeClient with mocked ccxt backend."""
    with patch("exchange_client._make_ccxt_exchange", return_value=mock_ex):
        return ExchangeClient("kucoin", "futures", cfg)


# ── 1. Factory tests ───────────────────────────────────────────────────────────

class TestFactory:
    @pytest.mark.parametrize("exchange,market", [
        ("kucoin", "spot"),
        ("kucoin", "futures"),
        ("binance", "spot"),
        ("binance", "futures"),
        ("bybit", "spot"),
        ("bybit", "futures"),
        ("okx", "spot"),
        ("okx", "futures"),
    ])
    def test_supported_exchanges_and_markets(self, exchange, market, cfg, mock_ex):
        """All 4 exchanges × 2 markets construct without error."""
        with patch("exchange_client._make_ccxt_exchange", return_value=mock_ex):
            c = ExchangeClient(exchange, market, cfg)
        assert c._exchange_name == exchange.lower()
        assert c._market == market

    def test_unsupported_exchange_raises_value_error(self, cfg):
        """Passing an unknown exchange name raises ValueError."""
        with pytest.raises(ValueError, match="Unsupported exchange"):
            _make_ccxt_exchange("kraken", "spot", cfg)

    def test_invalid_market_raises_value_error(self, cfg, mock_ex):
        """Passing an invalid market string raises ValueError from constructor."""
        with patch("exchange_client._make_ccxt_exchange", return_value=mock_ex):
            with pytest.raises(ValueError, match="market must be"):
                ExchangeClient("kucoin", "margin", cfg)

    def test_repr_contains_exchange_and_market(self, client):
        """__repr__ includes exchange name, market, and masked key."""
        r = repr(client)
        assert "kucoin" in r
        assert "spot" in r
        assert "***" in r


# ── 2. Balance tests ───────────────────────────────────────────────────────────

class TestGetBalance:
    def test_filters_metadata_keys(self, client):
        """info/free/used/total/debt keys are excluded from the result."""
        balance = client.get_balance()
        for metadata_key in ("info", "free", "used", "total", "debt"):
            assert metadata_key not in balance

    def test_returns_non_zero_assets(self, client):
        """Only assets with total > 0 are returned."""
        balance = client.get_balance()
        assert "USDT" in balance
        assert "BTC" in balance

    def test_returns_empty_dict_when_no_assets(self, client, mock_ex):
        """When all assets have zero total, returns empty dict."""
        mock_ex.fetch_balance.return_value = {
            "USDT": {"free": 0.0, "used": 0.0, "total": 0.0},
            "info": {}, "free": {}, "used": {}, "total": {}, "debt": {},
        }
        balance = client.get_balance()
        assert balance == {}

    def test_balance_structure(self, client):
        """Each returned asset has free/used/total keys."""
        balance = client.get_balance()
        for asset, info in balance.items():
            assert "free" in info
            assert "used" in info
            assert "total" in info


# ── 3. PlaceOrder tests ────────────────────────────────────────────────────────

class TestPlaceOrder:
    def test_market_order_rejects_price(self, client):
        """market order with a price raises ValueError."""
        with pytest.raises(ValueError, match="price must be None for market orders"):
            client.place_order("BTC/USDT", "buy", "market", 0.001, price=84000.0)

    def test_limit_order_requires_price(self, client):
        """limit order without a price raises ValueError."""
        with pytest.raises(ValueError, match="price is required for limit orders"):
            client.place_order("BTC/USDT", "buy", "limit", 0.001, price=None)

    def test_successful_market_order_returns_dict(self, client, mock_ex):
        """A valid market order returns a properly shaped dict."""
        mock_ex.create_order.return_value = {
            "id": "mkt_001", "status": "closed", "symbol": "BTC/USDT",
            "side": "buy", "amount": 0.001, "price": None,
        }
        result = client.place_order("BTC/USDT", "buy", "market", 0.001)
        assert result["order_id"] == "mkt_001"
        assert result["status"] == "closed"
        assert result["symbol"] == "BTC/USDT"

    def test_successful_limit_order_returns_dict(self, client, mock_ex):
        """A valid limit order returns a properly shaped dict."""
        mock_ex.create_order.return_value = {
            "id": "lmt_002", "status": "open", "symbol": "BTC/USDT",
            "side": "sell", "amount": 0.001, "price": 85000.0,
        }
        result = client.place_order("BTC/USDT", "sell", "limit", 0.001, price=85000.0)
        assert result["order_id"] == "lmt_002"
        assert result["price"] == 85000.0


# ── 4. StopOrder tests ────────────────────────────────────────────────────────

class TestPlaceStopOrder:
    def test_stop_market_rejects_price(self, client):
        """stop_market order with a price raises ValueError."""
        with pytest.raises(ValueError, match="price must be None for stop_market orders"):
            client.place_stop_order("BTC/USDT", "sell", 83000.0, "stop_market", 0.001, price=83000.0)

    def test_stop_limit_requires_price(self, client):
        """stop_limit order without a price raises ValueError."""
        with pytest.raises(ValueError, match="price is required for stop_limit orders"):
            client.place_stop_order("BTC/USDT", "sell", 83000.0, "stop_limit", 0.001, price=None)

    def test_stop_market_success(self, client, mock_ex):
        """Valid stop_market order returns a dict with stop_price."""
        mock_ex.create_order.return_value = {
            "id": "stop_001", "status": "open", "symbol": "BTC/USDT",
            "side": "sell", "amount": 0.001, "price": None,
        }
        result = client.place_stop_order("BTC/USDT", "sell", 83000.0, "stop_market", 0.001)
        assert result["stop_price"] == 83000.0
        assert result["order_id"] == "stop_001"

    def test_stop_limit_success(self, client, mock_ex):
        """Valid stop_limit order includes both stop_price and limit price."""
        mock_ex.create_order.return_value = {
            "id": "stop_002", "status": "open", "symbol": "BTC/USDT",
            "side": "sell", "amount": 0.001, "price": 82900.0,
        }
        result = client.place_stop_order("BTC/USDT", "sell", 83000.0, "stop_limit", 0.001, price=82900.0)
        assert result["stop_price"] == 83000.0
        assert result["price"] == 82900.0


# ── 5. TpslOrder tests ────────────────────────────────────────────────────────

class TestPlaceTpslOrder:
    def test_spot_raises_not_implemented(self, client):
        """place_tpsl_order() on a spot client raises NotImplementedError."""
        with pytest.raises(NotImplementedError, match="futures market"):
            client.place_tpsl_order("BTC/USDT:USDT", "buy", 0.001, tp_price=90000.0)

    def test_no_tp_or_sl_raises_value_error(self, futures_client):
        """Calling with neither tp_price nor sl_price raises ValueError."""
        with pytest.raises(ValueError, match="At least one of tp_price or sl_price"):
            futures_client.place_tpsl_order("BTC/USDT:USDT", "buy", 0.001)

    def test_tpsl_with_tp_only(self, futures_client, mock_ex):
        """place_tpsl_order with only tp_price succeeds and returns tp_price in result."""
        mock_ex.create_order.return_value = {
            "id": "tpsl_001", "status": "open", "symbol": "BTC/USDT:USDT",
            "side": "buy", "amount": 0.001, "price": None,
        }
        result = futures_client.place_tpsl_order("BTC/USDT:USDT", "buy", 0.001, tp_price=90000.0)
        assert result["tp_price"] == 90000.0
        assert result["sl_price"] is None

    def test_tpsl_with_sl_only(self, futures_client, mock_ex):
        """place_tpsl_order with only sl_price succeeds and returns sl_price in result."""
        mock_ex.create_order.return_value = {
            "id": "tpsl_002", "status": "open", "symbol": "BTC/USDT:USDT",
            "side": "buy", "amount": 0.001, "price": None,
        }
        result = futures_client.place_tpsl_order("BTC/USDT:USDT", "buy", 0.001, sl_price=78000.0)
        assert result["sl_price"] == 78000.0
        assert result["tp_price"] is None


# ── 6. FuturesOnly tests ──────────────────────────────────────────────────────

class TestFuturesOnlyMethods:
    def test_get_positions_raises_on_spot(self, client):
        """get_positions() raises NotImplementedError on spot market."""
        with pytest.raises(NotImplementedError, match="futures market"):
            client.get_positions()

    def test_set_leverage_raises_on_spot(self, client):
        """set_leverage() raises NotImplementedError on spot market."""
        with pytest.raises(NotImplementedError, match="futures market"):
            client.set_leverage("BTC/USDT:USDT", 10)

    def test_set_margin_mode_raises_on_spot(self, client):
        """set_margin_mode() raises NotImplementedError on spot market."""
        with pytest.raises(NotImplementedError, match="futures market"):
            client.set_margin_mode("BTC/USDT:USDT", "isolated")

    def test_get_realized_pnl_raises_on_spot(self, client):
        """get_realized_pnl() raises NotImplementedError on spot market."""
        with pytest.raises(NotImplementedError, match="futures market"):
            client.get_realized_pnl()

    def test_set_margin_mode_invalid_mode_raises_value_error(self, futures_client):
        """set_margin_mode() with an invalid mode raises ValueError."""
        with pytest.raises(ValueError, match="mode must be 'isolated' or 'cross'"):
            futures_client.set_margin_mode("BTC/USDT:USDT", "leveraged")

    def test_set_margin_mode_isolated_succeeds(self, futures_client, mock_ex):
        """set_margin_mode('isolated') calls underlying and returns dict."""
        result = futures_client.set_margin_mode("BTC/USDT:USDT", "isolated")
        assert result == {"symbol": "BTC/USDT:USDT", "mode": "isolated"}
        mock_ex.set_margin_mode.assert_called_once_with("isolated", "BTC/USDT:USDT")

    def test_set_leverage_succeeds(self, futures_client, mock_ex):
        """set_leverage() calls underlying and returns symbol/leverage dict."""
        result = futures_client.set_leverage("BTC/USDT:USDT", 20)
        assert result == {"symbol": "BTC/USDT:USDT", "leverage": 20}
        mock_ex.set_leverage.assert_called_once_with(20, "BTC/USDT:USDT")

    def test_get_positions_returns_list(self, futures_client, mock_ex):
        """get_positions() on futures returns the list from fetch_positions."""
        mock_ex.fetch_positions.return_value = [{"symbol": "BTC/USDT:USDT", "unrealizedPnl": "10.5"}]
        result = futures_client.get_positions()
        assert len(result) == 1
        assert result[0]["symbol"] == "BTC/USDT:USDT"
