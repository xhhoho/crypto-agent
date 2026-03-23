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


def test_mcp_chat_uses_mcp_system_prompt():
    """mcp_chat should use get_mcp_system_prompt, not get_system_prompt."""
    with patch("agent.ExchangeClient"), \
         patch("agent.ExchangeStream"), \
         patch("agent.Notifier"), \
         patch("agent.RiskManager"), \
         patch("agent.PersistenceStore"), \
         patch("agent.AutonomousAgent"), \
         patch("agent.anthropic") as mock_anthropic:

        from config import ExchangeConfig
        config = ExchangeConfig(
            exchange="kucoin", api_key="k", api_secret="s", passphrase="p"
        )
        from agent import TradingAgent
        agent = TradingAgent(config, "kucoin")

        mock_response = MagicMock()
        mock_response.stop_reason = "end_turn"
        text_block = MagicMock()
        text_block.text = "Done"
        text_block.type = "text"
        mock_response.content = [text_block]
        mock_anthropic.Anthropic.return_value.messages.create.return_value = mock_response

        result = agent.mcp_chat("check BTC price")

        call_args = mock_anthropic.Anthropic.return_value.messages.create.call_args
        system_prompt = call_args.kwargs.get("system", "") or call_args[1].get("system", "")
        assert "MCP" in system_prompt
        assert "确认" not in system_prompt
        assert result == "Done"


def test_mcp_chat_is_stateless():
    """Each mcp_chat call should use a fresh message list."""
    with patch("agent.ExchangeClient"), \
         patch("agent.ExchangeStream"), \
         patch("agent.Notifier"), \
         patch("agent.RiskManager"), \
         patch("agent.PersistenceStore"), \
         patch("agent.AutonomousAgent"), \
         patch("agent.anthropic") as mock_anthropic:

        from config import ExchangeConfig
        config = ExchangeConfig(
            exchange="kucoin", api_key="k", api_secret="s", passphrase="p"
        )
        from agent import TradingAgent
        agent = TradingAgent(config, "kucoin")

        mock_response = MagicMock()
        mock_response.stop_reason = "end_turn"
        text_block = MagicMock()
        text_block.text = "Reply"
        text_block.type = "text"
        mock_response.content = [text_block]
        mock_anthropic.Anthropic.return_value.messages.create.return_value = mock_response

        agent.mcp_chat("first call")
        agent.mcp_chat("second call")

        calls = mock_anthropic.Anthropic.return_value.messages.create.call_args_list
        for call in calls:
            messages = call.kwargs.get("messages", []) or call[1].get("messages", [])
            user_msgs = [m for m in messages if m["role"] == "user"]
            assert len(user_msgs) == 1
