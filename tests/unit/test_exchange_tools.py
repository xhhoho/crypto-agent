"""Unit tests for tools/exchange_tools.py."""
import pytest
from unittest.mock import MagicMock
from tools.exchange_tools import execute_tool, TOOL_SCHEMAS, TOOL_HANDLERS


class TestToolRegistry:
    def test_schema_count(self):
        assert len(TOOL_SCHEMAS) == 34

    def test_handler_count(self):
        assert len(TOOL_HANDLERS) == 34

    def test_schemas_and_handlers_match(self):
        schema_names = {s["name"] for s in TOOL_SCHEMAS}
        handler_names = set(TOOL_HANDLERS.keys())
        assert schema_names == handler_names

    def test_unknown_tool(self):
        result = execute_tool("nonexistent_tool", {}, {})
        assert "未知工具" in result


class TestBalanceHandler:
    def test_success(self, mock_clients):
        result = execute_tool("get_balance", {"market": "spot"}, mock_clients)
        assert "USDT" in result

    def test_empty_balance(self, mock_clients):
        mock_clients["spot"]._exchange.fetch_balance.return_value = {
            "info": {}, "free": {}, "used": {}, "total": {}, "debt": {},
        }
        result = execute_tool("get_balance", {"market": "spot"}, mock_clients)
        assert "暂无资产" in result


class TestTickerHandler:
    def test_success(self, mock_clients):
        result = execute_tool("get_ticker", {"market": "spot", "symbol": "BTC/USDT"}, mock_clients)
        assert "最新价" in result


class TestPlaceOrderHandler:
    def test_success(self, mock_clients):
        result = execute_tool("place_order", {
            "market": "spot", "symbol": "BTC/USDT", "side": "buy",
            "order_type": "limit", "amount": 0.001, "price": 84000,
        }, mock_clients)
        assert "下单成功" in result

    def test_insufficient_funds(self, mock_clients):
        import ccxt
        mock_clients["spot"]._exchange.create_order.side_effect = ccxt.InsufficientFunds()
        result = execute_tool("place_order", {
            "market": "spot", "symbol": "BTC/USDT", "side": "buy",
            "order_type": "market", "amount": 999,
        }, mock_clients)
        assert "余额不足" in result


class TestCancelOrderHandler:
    def test_success(self, mock_clients):
        result = execute_tool("cancel_order", {
            "market": "spot", "order_id": "o1", "symbol": "BTC/USDT",
        }, mock_clients)
        assert "撤单成功" in result

    def test_order_not_found(self, mock_clients):
        import ccxt
        mock_clients["spot"]._exchange.cancel_order.side_effect = ccxt.OrderNotFound()
        result = execute_tool("cancel_order", {
            "market": "spot", "order_id": "bad", "symbol": "BTC/USDT",
        }, mock_clients)
        assert "不存在" in result


class TestRiskHandlers:
    def test_get_risk_status(self, mock_clients):
        mock_clients["risk"].get_status.return_value = {
            "circuit_broken": False, "circuit_reason": "",
            "session_loss_usdt": 0, "consecutive_losses": 0,
            "max_session_loss_usdt": 500, "max_consecutive_losses": 5,
            "max_position_pct": 20, "symbol_whitelist": [],
        }
        result = execute_tool("get_risk_status", {}, mock_clients)
        assert "正常" in result

    def test_resume_trading(self, mock_clients):
        result = execute_tool("resume_trading", {}, mock_clients)
        assert "恢复" in result

    def test_record_trade_result(self, mock_clients):
        mock_clients["risk"].get_status.return_value = {
            "circuit_broken": False, "session_loss_usdt": 50.0,
            "consecutive_losses": 1,
        }
        result = execute_tool("record_trade_result", {"pnl": -50.0}, mock_clients)
        assert "已记录" in result

    def test_risk_not_initialized(self):
        result = execute_tool("get_risk_status", {}, {})
        assert "未初始化" in result


class TestAutonomousHandlers:
    def test_start(self, mock_clients):
        result = execute_tool("start_autonomous", {}, mock_clients)
        assert "启动" in result

    def test_stop(self, mock_clients):
        result = execute_tool("stop_autonomous", {}, mock_clients)
        assert "停止" in result

    def test_not_initialized(self):
        result = execute_tool("start_autonomous", {}, {})
        assert "未初始化" in result


class TestNotificationHandlers:
    def test_send(self, mock_clients):
        mock_clients["notifier"].send.return_value = {"sent": 1}
        result = execute_tool("send_notification", {"message": "test"}, mock_clients)
        assert "已发送" in result

    def test_no_backends(self, mock_clients):
        mock_clients["notifier"].send.return_value = {"sent": 0, "reason": "no backends configured"}
        result = execute_tool("send_notification", {"message": "test"}, mock_clients)
        assert "未配置" in result


class TestPersistenceHandlers:
    def test_get_memory_empty(self, mock_clients):
        mock_clients["store"].get_memory.return_value = {}
        result = execute_tool("get_memory", {}, mock_clients)
        assert "为空" in result

    def test_set_memory(self, mock_clients):
        result = execute_tool("set_memory", {"key": "k", "value": "v"}, mock_clients)
        assert "已记住" in result


class TestPriceAlertHandlers:
    def test_set_alert(self, mock_clients):
        mock_clients["stream"].add_price_alert.return_value = 1
        result = execute_tool("set_price_alert", {
            "symbol": "BTC/USDT", "price": 80000, "direction": "below",
        }, mock_clients)
        assert "已设置" in result

    def test_list_alerts_empty(self, mock_clients):
        mock_clients["stream"].list_alerts.return_value = []
        result = execute_tool("list_price_alerts", {}, mock_clients)
        assert "无" in result
