"""Unit tests for exchange_stream.py."""
import time
import pytest
from unittest.mock import MagicMock
from exchange_stream import ExchangeStream, PriceAlert


class TestPriceAlert:
    """Test the PriceAlert dataclass."""

    def test_describe_above(self):
        """PriceAlert.describe() shows correct direction for 'above' alert."""
        a = PriceAlert(id=1, symbol="BTC/USDT", price=90000.0, direction="above")
        assert "上涨至" in a.describe()
        assert "等待中" in a.describe()

    def test_describe_below(self):
        """PriceAlert.describe() shows correct direction for 'below' alert."""
        a = PriceAlert(id=2, symbol="ETH/USDT", price=3000.0, direction="below")
        assert "下跌至" in a.describe()
        assert "等待中" in a.describe()

    def test_describe_fired(self):
        """PriceAlert.describe() shows fired status when alert has been triggered."""
        a = PriceAlert(id=1, symbol="BTC/USDT", price=90000.0, direction="below", fired=True)
        assert "已触发" in a.describe()
        assert "下跌至" in a.describe()

    def test_describe_with_callback(self):
        """PriceAlert.describe() indicates presence of callback."""
        cb = MagicMock()
        a = PriceAlert(id=3, symbol="BTC/USDT", price=80000.0, direction="below", callback=cb)
        assert "有回调" in a.describe()

    def test_describe_without_callback(self):
        """PriceAlert.describe() does not show callback indicator when callback is None."""
        a = PriceAlert(id=4, symbol="BTC/USDT", price=80000.0, direction="below", callback=None)
        assert "有回调" not in a.describe()


class TestAlertManagement:
    """Test alert CRUD operations (add, list, remove)."""

    @pytest.fixture
    def stream(self, mock_config):
        """Create an ExchangeStream instance (not started)."""
        return ExchangeStream("kucoin", mock_config)

    def test_add_and_list(self, stream):
        """Adding an alert should appear in list_alerts()."""
        aid = stream.add_price_alert("BTC/USDT", 80000.0, "below")
        alerts = stream.list_alerts()
        assert len(alerts) == 1
        assert alerts[0].id == aid
        assert alerts[0].symbol == "BTC/USDT"
        assert alerts[0].price == 80000.0
        assert alerts[0].direction == "below"

    def test_add_multiple(self, stream):
        """Multiple alerts should each receive unique IDs."""
        aid1 = stream.add_price_alert("BTC/USDT", 80000.0, "below")
        aid2 = stream.add_price_alert("ETH/USDT", 3000.0, "above")
        alerts = stream.list_alerts()
        assert len(alerts) == 2
        assert aid1 != aid2
        assert {alerts[0].id, alerts[1].id} == {aid1, aid2}

    def test_remove(self, stream):
        """Removing an alert by ID should remove it from list_alerts()."""
        aid = stream.add_price_alert("BTC/USDT", 80000.0, "below")
        assert stream.remove_alert(aid) is True
        assert stream.list_alerts() == []

    def test_remove_nonexistent(self, stream):
        """Removing a non-existent alert ID should return False."""
        assert stream.remove_alert(999) is False

    def test_remove_specific_from_multiple(self, stream):
        """Removing one alert should not affect others."""
        aid1 = stream.add_price_alert("BTC/USDT", 80000.0, "below")
        aid2 = stream.add_price_alert("ETH/USDT", 3000.0, "above")
        stream.remove_alert(aid1)
        alerts = stream.list_alerts()
        assert len(alerts) == 1
        assert alerts[0].id == aid2

    def test_invalid_direction_raises(self, stream):
        """Adding alert with invalid direction should raise ValueError."""
        with pytest.raises(ValueError, match="direction must be"):
            stream.add_price_alert("BTC/USDT", 80000.0, "sideways")

    def test_list_alerts_returns_copy(self, stream):
        """list_alerts() should return a copy, not the internal list."""
        stream.add_price_alert("BTC/USDT", 80000.0, "below")
        alerts1 = stream.list_alerts()
        alerts2 = stream.list_alerts()
        assert alerts1 is not alerts2  # Different list objects
        assert alerts1 == alerts2  # But same content


class TestCheckAlerts:
    """Test the _check_alerts logic (triggering alerts based on price)."""

    @pytest.fixture
    def stream(self, mock_config):
        """Create an ExchangeStream instance (not started)."""
        return ExchangeStream("kucoin", mock_config)

    def test_below_triggers(self, stream):
        """Alert with 'below' direction should fire when price <= threshold."""
        stream.add_price_alert("BTC/USDT", 80000.0, "below")
        stream._check_alerts("BTC/USDT", 79000.0)
        assert stream.list_alerts()[0].fired is True

    def test_below_at_threshold(self, stream):
        """Alert with 'below' direction should fire when price == threshold."""
        stream.add_price_alert("BTC/USDT", 80000.0, "below")
        stream._check_alerts("BTC/USDT", 80000.0)
        assert stream.list_alerts()[0].fired is True

    def test_below_does_not_trigger(self, stream):
        """Alert with 'below' direction should not fire when price > threshold."""
        stream.add_price_alert("BTC/USDT", 80000.0, "below")
        stream._check_alerts("BTC/USDT", 81000.0)
        assert stream.list_alerts()[0].fired is False

    def test_above_triggers(self, stream):
        """Alert with 'above' direction should fire when price >= threshold."""
        stream.add_price_alert("BTC/USDT", 90000.0, "above")
        stream._check_alerts("BTC/USDT", 91000.0)
        assert stream.list_alerts()[0].fired is True

    def test_above_at_threshold(self, stream):
        """Alert with 'above' direction should fire when price == threshold."""
        stream.add_price_alert("BTC/USDT", 90000.0, "above")
        stream._check_alerts("BTC/USDT", 90000.0)
        assert stream.list_alerts()[0].fired is True

    def test_above_does_not_trigger(self, stream):
        """Alert with 'above' direction should not fire when price < threshold."""
        stream.add_price_alert("BTC/USDT", 90000.0, "above")
        stream._check_alerts("BTC/USDT", 89000.0)
        assert stream.list_alerts()[0].fired is False

    def test_already_fired_does_not_trigger_again(self, stream):
        """An already-fired alert should not be triggered again."""
        stream.add_price_alert("BTC/USDT", 80000.0, "below")
        stream._check_alerts("BTC/USDT", 79000.0)
        assert stream.list_alerts()[0].fired is True
        # Call again with even lower price
        stream._check_alerts("BTC/USDT", 78000.0)
        # Should still be marked as fired only once (no duplicate firing)
        assert stream.list_alerts()[0].fired is True

    def test_wrong_symbol_does_not_trigger(self, stream):
        """Alert for BTC/USDT should not fire on ETH/USDT price check."""
        stream.add_price_alert("BTC/USDT", 80000.0, "below")
        stream._check_alerts("ETH/USDT", 79000.0)
        assert stream.list_alerts()[0].fired is False

    def test_callback_called_when_alert_fires(self, stream):
        """When an alert fires, its callback should be called in a daemon thread."""
        cb = MagicMock()
        stream.add_price_alert("BTC/USDT", 80000.0, "below", callback=cb)
        stream._check_alerts("BTC/USDT", 79000.0)
        # Give the thread a moment to execute
        time.sleep(0.1)
        cb.assert_called_once()

    def test_callback_not_called_for_unfired_alert(self, stream):
        """When an alert does not fire, callback should not be called."""
        cb = MagicMock()
        stream.add_price_alert("BTC/USDT", 80000.0, "below", callback=cb)
        stream._check_alerts("BTC/USDT", 81000.0)
        cb.assert_not_called()

    def test_callback_not_called_twice_for_already_fired(self, stream):
        """Callback should only be called once when alert fires, not on re-check."""
        cb = MagicMock()
        stream.add_price_alert("BTC/USDT", 80000.0, "below", callback=cb)
        stream._check_alerts("BTC/USDT", 79000.0)
        time.sleep(0.1)
        # Call again
        stream._check_alerts("BTC/USDT", 78000.0)
        time.sleep(0.1)
        # Callback should only have been called once
        assert cb.call_count == 1

    def test_multiple_alerts_check(self, stream):
        """Multiple alerts for different symbols should each be checked independently."""
        stream.add_price_alert("BTC/USDT", 80000.0, "below")
        stream.add_price_alert("ETH/USDT", 3000.0, "above")
        stream._check_alerts("BTC/USDT", 79000.0)
        stream._check_alerts("ETH/USDT", 3100.0)
        alerts = stream.list_alerts()
        assert alerts[0].fired is True  # BTC alert fires
        assert alerts[1].fired is True  # ETH alert fires
