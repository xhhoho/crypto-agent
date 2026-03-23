"""Integration tests for spot trading — read-only + safe limit order."""
import pytest


@pytest.mark.integration
class TestSpotIntegration:
    def test_balance(self, live_spot):
        balance = live_spot.get_balance()
        assert isinstance(balance, dict)

    def test_ticker(self, live_spot):
        ticker = live_spot.get_ticker("BTC/USDT")
        assert ticker["last"] > 0
        assert ticker["bid"] > 0

    def test_place_and_cancel(self, live_spot):
        ticker = live_spot.get_ticker("BTC/USDT")
        price = round(ticker["last"] * 0.5, 2)
        order = live_spot.place_order("BTC/USDT", "buy", "limit", 0.0001, price=price)
        assert order["order_id"]
        result = live_spot.cancel_order(order["order_id"], "BTC/USDT")
        assert result["status"] == "canceled"
