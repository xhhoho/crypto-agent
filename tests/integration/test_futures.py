"""Integration tests for futures — read-only."""
import pytest


@pytest.mark.integration
class TestFuturesIntegration:
    def test_balance(self, live_futures):
        balance = live_futures.get_balance()
        assert isinstance(balance, dict)

    def test_ticker(self, live_futures):
        ticker = live_futures.get_ticker("BTC/USDT:USDT")
        assert ticker["last"] > 0

    def test_positions(self, live_futures):
        positions = live_futures.get_positions()
        assert isinstance(positions, list)
