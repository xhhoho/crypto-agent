"""Unit tests for agent.py."""
import pytest
from unittest.mock import patch, MagicMock
from agent import TradingAgent
from risk_manager import RiskViolationError


@pytest.fixture
def agent(mock_config):
    with patch("agent.ExchangeClient"), \
         patch("agent.ExchangeStream"), \
         patch("agent.Notifier"), \
         patch("agent.RiskManager") as MockRisk, \
         patch("agent.PersistenceStore"), \
         patch("agent.AutonomousAgent"), \
         patch("agent.anthropic.Anthropic"):
        MockRisk.return_value.check_order = MagicMock()
        a = TradingAgent(mock_config, "kucoin")
    return a


class TestExecuteWithRisk:
    def test_order_tools_call_risk_check(self, agent):
        agent._risk.check_order = MagicMock()
        with patch("agent.execute_tool", return_value="下单成功"):
            agent._execute_with_risk("place_order", {
                "market": "spot", "symbol": "BTC/USDT",
                "side": "buy", "order_type": "market", "amount": 0.001,
            })
        agent._risk.check_order.assert_called_once()

    def test_non_order_tools_skip_risk(self, agent):
        agent._risk.check_order = MagicMock()
        with patch("agent.execute_tool", return_value="ok"):
            agent._execute_with_risk("get_balance", {"market": "spot"})
        agent._risk.check_order.assert_not_called()

    def test_risk_violation_returns_error(self, agent):
        agent._risk.check_order.side_effect = RiskViolationError("blocked")
        result = agent._execute_with_risk("place_order", {
            "market": "spot", "symbol": "BTC/USDT",
            "side": "buy", "order_type": "market", "amount": 0.001,
        })
        assert "风控拦截" in result

    def test_successful_order_logged(self, agent):
        with patch("agent.execute_tool", return_value="下单成功"):
            agent._execute_with_risk("place_order", {
                "market": "spot", "symbol": "BTC/USDT",
                "side": "buy", "order_type": "market", "amount": 0.001,
            })
        agent._store.log_trade.assert_called_once()


class TestReset:
    def test_clears_messages(self, agent):
        agent._messages.append({"role": "user", "content": "test"})
        agent.reset()
        assert agent._messages == []
