"""Unit tests for risk_manager.py."""
import pytest
from unittest.mock import MagicMock
from risk_manager import RiskManager, RiskViolationError, CircuitBreakerError


@pytest.fixture
def clients():
    spot = MagicMock()
    spot.get_balance.return_value = {"USDT": {"free": 1000, "used": 0, "total": 1000}}
    spot.list_open_orders.return_value = []
    futures = MagicMock()
    futures.list_open_orders.return_value = []
    futures.get_positions.return_value = []
    return {"spot": spot, "futures": futures}


@pytest.fixture
def rm(tmp_risk_config):
    return RiskManager(config_path=tmp_risk_config)


class TestCircuitBreaker:
    def test_not_tripped_initially(self, rm):
        status = rm.get_status()
        assert status["circuit_broken"] is False
        assert status["circuit_reason"] == ""

    def test_session_loss_trips_circuit(self, rm):
        # max_session_loss_usdt = 500; lose 500 exactly to trip
        rm.record_trade_result(pnl=-500.0)
        status = rm.get_status()
        assert status["circuit_broken"] is True
        assert "亏损" in status["circuit_reason"]

    def test_session_loss_below_threshold_does_not_trip(self, rm):
        rm.record_trade_result(pnl=-499.0)
        assert rm.get_status()["circuit_broken"] is False

    def test_consecutive_losses_trips_circuit(self, rm):
        # max_consecutive_losses = 5; record 5 small losses
        for _ in range(5):
            rm.record_trade_result(pnl=-1.0)
        status = rm.get_status()
        assert status["circuit_broken"] is True
        assert "连续" in status["circuit_reason"]

    def test_win_resets_consecutive_losses(self, rm):
        for _ in range(4):
            rm.record_trade_result(pnl=-1.0)
        rm.record_trade_result(pnl=10.0)
        assert rm.get_status()["consecutive_losses"] == 0
        assert rm.get_status()["circuit_broken"] is False

    def test_resume_clears_circuit(self, rm):
        rm.record_trade_result(pnl=-500.0)
        assert rm.get_status()["circuit_broken"] is True
        rm.resume()
        status = rm.get_status()
        assert status["circuit_broken"] is False
        assert status["circuit_reason"] == ""

    def test_check_order_blocked_when_tripped(self, rm, clients):
        rm.record_trade_result(pnl=-500.0)
        with pytest.raises(CircuitBreakerError):
            rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.001, 84000, clients)


class TestCheckOrder:
    def test_passes_valid_order(self, rm, clients):
        # Should not raise for a valid small buy
        rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.001, 84000, clients)

    def test_symbol_whitelist_blocks_unlisted_symbol(self, tmp_path, clients):
        config = tmp_path / "risk_config.yaml"
        config.write_text(
            "symbol_whitelist: [ETH/USDT]\n"
            "min_order_usdt: 1.0\n"
            "max_position_pct: 20.0\n"
            "max_open_orders: 10\n"
            "max_open_positions: 5\n"
            "max_session_loss_usdt: 500.0\n"
            "max_consecutive_losses: 5\n"
            "emergency_close_enabled: true\n"
        )
        rm = RiskManager(config_path=str(config))
        with pytest.raises(RiskViolationError, match="白名单"):
            rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.001, 84000, clients)

    def test_symbol_whitelist_allows_listed_symbol(self, tmp_path, clients):
        config = tmp_path / "risk_config.yaml"
        config.write_text(
            "symbol_whitelist: [BTC/USDT]\n"
            "min_order_usdt: 1.0\n"
            "max_position_pct: 20.0\n"
            "max_open_orders: 10\n"
            "max_open_positions: 5\n"
            "max_session_loss_usdt: 500.0\n"
            "max_consecutive_losses: 5\n"
            "emergency_close_enabled: true\n"
        )
        rm = RiskManager(config_path=str(config))
        # Should not raise
        rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.001, 84000, clients)

    def test_min_order_blocks_tiny_order(self, rm, clients):
        # 0.00001 BTC * 84000 = 0.84 USDT < min_order_usdt=1.0
        with pytest.raises(RiskViolationError, match="最小下单"):
            rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.00001, 84000, clients)

    def test_max_position_pct_blocks_oversized_buy(self, rm, clients):
        # USDT balance = 1000, max_position_pct=20% => max 200 USDT
        # 0.003 BTC * 84000 = 252 USDT > 200 USDT (25.2%)
        with pytest.raises(RiskViolationError, match="上限"):
            rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.003, 84000, clients)

    def test_max_open_orders_blocks_when_full(self, rm, clients):
        # Fill spot open orders to exactly max_open_orders=10
        clients["spot"].list_open_orders.return_value = [{}] * 10
        with pytest.raises(RiskViolationError, match="挂单"):
            rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.001, 84000, clients)

    def test_max_positions_blocks_futures_when_full(self, rm, clients):
        # Fill futures positions to max_open_positions=5
        clients["futures"].get_positions.return_value = [{}] * 5
        with pytest.raises(RiskViolationError, match="持仓"):
            rm.check_order("futures", "BTC/USDT", "buy", "limit", 0.001, 84000, clients)

    def test_market_order_skips_price_checks(self, rm, clients):
        # price=None => min_order_usdt and max_position_pct checks are skipped
        # amount is huge but price is None so no checks — should pass
        rm.check_order("spot", "BTC/USDT", "buy", "market", 9999, None, clients)

    def test_sell_skips_position_pct_check(self, rm, clients):
        # Selling a huge amount would exceed max_position_pct if it were a buy,
        # but sells skip that check
        rm.check_order("spot", "BTC/USDT", "sell", "limit", 0.003, 84000, clients)


class TestEmergencyCloseAll:
    def test_cancels_orders_and_closes_positions(self, rm, clients):
        clients["spot"].list_open_orders.return_value = [
            {"order_id": "s1", "symbol": "BTC/USDT"},
        ]
        clients["futures"].list_open_orders.return_value = [
            {"order_id": "f1", "symbol": "ETH/USDT"},
        ]
        clients["futures"].get_positions.return_value = [
            {"symbol": "BTC/USDT", "side": "long", "contracts": 1},
        ]

        actions = rm.emergency_close_all(clients)

        clients["spot"].cancel_order.assert_called_once_with("s1", "BTC/USDT")
        clients["futures"].cancel_order.assert_called_once_with("f1", "ETH/USDT")
        clients["futures"].place_order.assert_called_once_with(
            "BTC/USDT", "sell", "market", 1, params={"reduceOnly": True}
        )
        assert any("撤单 spot" in a for a in actions)
        assert any("撤单 futures" in a for a in actions)
        assert any("平仓" in a for a in actions)

    def test_disabled_returns_message(self, tmp_path, clients):
        config = tmp_path / "risk_config.yaml"
        config.write_text(
            "emergency_close_enabled: false\n"
            "max_position_pct: 20.0\n"
            "max_open_orders: 10\n"
            "max_open_positions: 5\n"
            "min_order_usdt: 1.0\n"
            "max_session_loss_usdt: 500.0\n"
            "max_consecutive_losses: 5\n"
        )
        rm = RiskManager(config_path=str(config))
        rm.get_status()  # triggers _reload_config
        actions = rm.emergency_close_all(clients)
        assert len(actions) == 1
        assert "禁用" in actions[0]


class TestHotReload:
    def test_config_changes_take_effect(self, tmp_path, clients):
        config = tmp_path / "risk_config.yaml"
        config.write_text(
            "max_position_pct: 20.0\n"
            "max_open_orders: 10\n"
            "max_open_positions: 5\n"
            "symbol_whitelist: []\n"
            "min_order_usdt: 1.0\n"
            "max_session_loss_usdt: 500.0\n"
            "max_consecutive_losses: 5\n"
            "emergency_close_enabled: true\n"
        )
        rm = RiskManager(config_path=str(config))
        # Initial load passes for BTC/USDT
        rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.001, 84000, clients)

        # Update config to whitelist only ETH/USDT
        config.write_text(
            "max_position_pct: 20.0\n"
            "max_open_orders: 10\n"
            "max_open_positions: 5\n"
            "symbol_whitelist: [ETH/USDT]\n"
            "min_order_usdt: 1.0\n"
            "max_session_loss_usdt: 500.0\n"
            "max_consecutive_losses: 5\n"
            "emergency_close_enabled: true\n"
        )
        # Force reload by resetting mtime sentinel
        rm._config_mtime = 0.0

        with pytest.raises(RiskViolationError, match="白名单"):
            rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.001, 84000, clients)

    def test_missing_config_uses_defaults(self, tmp_path, clients):
        config = tmp_path / "nonexistent_risk_config.yaml"
        rm = RiskManager(config_path=str(config))
        # Default config: no whitelist, min_order=1, etc.
        # A valid small order should pass with defaults
        rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.001, 84000, clients)
        status = rm.get_status()
        assert status["circuit_broken"] is False
