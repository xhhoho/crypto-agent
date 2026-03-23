"""Integration tests for WebSocket stream."""
import time
import pytest


@pytest.mark.integration
@pytest.mark.timeout(15)
class TestStreamIntegration:
    def test_receives_price(self, live_stream):
        live_stream.add_price_alert("BTC/USDT", 1.0, "above")
        for _ in range(20):
            price = live_stream.get_latest_price("BTC/USDT")
            if price is not None:
                assert price > 0
                return
            time.sleep(0.5)
        pytest.fail("No price received within timeout")
