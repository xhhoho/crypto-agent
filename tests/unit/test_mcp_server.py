"""Unit tests for mcp_server.py — verify tool dispatch, risk checks, and arg parsing."""
import importlib
import sys

import pytest
from unittest.mock import patch, MagicMock


@pytest.fixture(autouse=True)
def _patch_mcp_server_init(monkeypatch):
    """Patch external dependencies so mcp_server module loads without .env or exchange."""
    monkeypatch.setenv("TRADING_EXCHANGE", "kucoin")
    monkeypatch.setenv("KUCOIN_API_KEY", "test_key")
    monkeypatch.setenv("KUCOIN_API_SECRET", "test_secret")
    monkeypatch.setenv("KUCOIN_PASSPHRASE", "test_pass")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test_anthropic")


@pytest.fixture
def mcp_module(_patch_mcp_server_init):
    """Import mcp_server with all external I/O patched.

    Patches the heavy constructors (ccxt, ExchangeStream, anthropic) so the
    module-level ``TradingAgent(...)`` call succeeds without real credentials.
    After the test, the module is removed from ``sys.modules`` so a fresh
    reload happens next time.
    """
    with patch("exchange_client._make_ccxt_exchange", return_value=MagicMock()), \
         patch("exchange_stream.ExchangeStream.start"), \
         patch("exchange_stream.ExchangeStream._run_loop"), \
         patch("agent.anthropic") as mock_anthropic:
        mock_anthropic.Anthropic.return_value = MagicMock()
        # Remove cached module so reload picks up patched env
        sys.modules.pop("mcp_server", None)
        import mcp_server
        yield mcp_server
    # Cleanup so next test gets a fresh import
    sys.modules.pop("mcp_server", None)


# ── Tool existence ───────────────────────────────────────────────────────────


class TestToolExistence:
    EXPECTED_TOOLS = [
        "get_balance", "get_ticker", "get_positions", "get_account_overview",
        "list_open_orders", "get_fills", "get_order", "get_realized_pnl",
        "get_risk_status", "place_order", "place_stop_order", "place_tpsl_order",
        "cancel_order", "set_leverage", "set_margin_mode", "resume_trading",
        "emergency_close_all", "send_notification", "analyze_and_trade",
    ]

    def test_all_tools_are_callable(self, mcp_module):
        for name in self.EXPECTED_TOOLS:
            fn = getattr(mcp_module, name, None)
            assert fn is not None, f"Tool {name!r} not found in mcp_server"
            assert callable(fn), f"Tool {name!r} is not callable"

    def test_tool_count(self, mcp_module):
        count = len(self.EXPECTED_TOOLS)
        assert count == 19


# ── Query tool dispatch ──────────────────────────────────────────────────────


class TestQueryToolDispatch:
    def test_get_balance_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            result = mcp_module.get_balance("spot")
            mock.assert_called_once_with("get_balance", {"market": "spot"}, mcp_module._clients)
            assert result == "ok"

    def test_get_ticker_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.get_ticker("futures", "BTC/USDT:USDT")
            mock.assert_called_once_with(
                "get_ticker",
                {"market": "futures", "symbol": "BTC/USDT:USDT"},
                mcp_module._clients,
            )

    def test_get_positions_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.get_positions()
            mock.assert_called_once_with("get_positions", {}, mcp_module._clients)

    def test_get_account_overview_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.get_account_overview("futures")
            mock.assert_called_once_with(
                "get_account_overview", {"market": "futures"}, mcp_module._clients,
            )

    def test_list_open_orders_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.list_open_orders("spot")
            mock.assert_called_once_with(
                "list_open_orders", {"market": "spot"}, mcp_module._clients,
            )

    def test_get_fills_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.get_fills("spot", "BTC/USDT", 10)
            mock.assert_called_once_with(
                "get_fills",
                {"market": "spot", "symbol": "BTC/USDT", "limit": 10},
                mcp_module._clients,
            )

    def test_get_fills_without_symbol(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.get_fills("futures")
            params = mock.call_args[0][1]
            assert "symbol" not in params
            assert params["market"] == "futures"

    def test_get_order_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.get_order("spot", "order_123", "BTC/USDT")
            mock.assert_called_once_with(
                "get_order",
                {"market": "spot", "order_id": "order_123", "symbol": "BTC/USDT"},
                mcp_module._clients,
            )

    def test_get_realized_pnl_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.get_realized_pnl("BTC/USDT:USDT")
            mock.assert_called_once_with(
                "get_realized_pnl",
                {"symbol": "BTC/USDT:USDT"},
                mcp_module._clients,
            )

    def test_get_realized_pnl_without_symbol(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.get_realized_pnl()
            mock.assert_called_once_with("get_realized_pnl", {}, mcp_module._clients)

    def test_get_risk_status_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.get_risk_status()
            mock.assert_called_once_with("get_risk_status", {}, mcp_module._clients)

    def test_set_leverage_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.set_leverage("BTC/USDT:USDT", 10)
            mock.assert_called_once_with(
                "set_leverage",
                {"symbol": "BTC/USDT:USDT", "leverage": 10},
                mcp_module._clients,
            )

    def test_set_margin_mode_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.set_margin_mode("BTC/USDT:USDT", "isolated")
            mock.assert_called_once_with(
                "set_margin_mode",
                {"symbol": "BTC/USDT:USDT", "mode": "isolated"},
                mcp_module._clients,
            )

    def test_resume_trading_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.resume_trading()
            mock.assert_called_once_with("resume_trading", {}, mcp_module._clients)

    def test_emergency_close_all_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.emergency_close_all()
            mock.assert_called_once_with("emergency_close_all", {}, mcp_module._clients)

    def test_send_notification_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.send_notification("hello", "WARNING")
            mock.assert_called_once_with(
                "send_notification",
                {"message": "hello", "level": "WARNING"},
                mcp_module._clients,
            )


# ── Trade tools — risk checks ───────────────────────────────────────────────


class TestTradeToolsRisk:
    def test_place_order_uses_execute_with_risk(self, mcp_module):
        with patch.object(mcp_module._agent, "_execute_with_risk", return_value="ok") as mock:
            result = mcp_module.place_order("spot", "BTC/USDT", "buy", "limit", 0.001, 84000.0)
            mock.assert_called_once_with("place_order", {
                "market": "spot", "symbol": "BTC/USDT", "side": "buy",
                "order_type": "limit", "amount": 0.001, "price": 84000.0,
            })
            assert result == "ok"

    def test_place_order_market_no_price(self, mcp_module):
        with patch.object(mcp_module._agent, "_execute_with_risk", return_value="ok") as mock:
            mcp_module.place_order("spot", "BTC/USDT", "buy", "market", 0.001)
            params = mock.call_args[0][1]
            assert "price" not in params

    def test_place_stop_order_uses_execute_with_risk(self, mcp_module):
        with patch.object(mcp_module._agent, "_execute_with_risk", return_value="ok") as mock:
            mcp_module.place_stop_order("futures", "BTC/USDT:USDT", "sell", 80000.0, "stop_market", 0.01)
            mock.assert_called_once()
            assert mock.call_args[0][0] == "place_stop_order"

    def test_place_stop_order_params(self, mcp_module):
        with patch.object(mcp_module._agent, "_execute_with_risk", return_value="ok") as mock:
            mcp_module.place_stop_order("futures", "BTC/USDT:USDT", "sell", 80000.0, "stop_market", 0.01)
            params = mock.call_args[0][1]
            assert params["stop_price"] == 80000.0
            assert params["market"] == "futures"
            assert params["side"] == "sell"
            assert "price" not in params  # stop_market has no price

    def test_place_stop_order_with_price(self, mcp_module):
        with patch.object(mcp_module._agent, "_execute_with_risk", return_value="ok") as mock:
            mcp_module.place_stop_order("futures", "BTC/USDT:USDT", "sell", 80000.0, "stop_limit", 0.01, 79500.0)
            params = mock.call_args[0][1]
            assert params["price"] == 79500.0

    def test_place_tpsl_order_uses_execute_with_risk(self, mcp_module):
        with patch.object(mcp_module._agent, "_execute_with_risk", return_value="ok") as mock:
            mcp_module.place_tpsl_order("BTC/USDT:USDT", "buy", 0.01, tp_price=90000.0, sl_price=80000.0)
            mock.assert_called_once()
            assert mock.call_args[0][0] == "place_tpsl_order"

    def test_place_tpsl_order_params(self, mcp_module):
        with patch.object(mcp_module._agent, "_execute_with_risk", return_value="ok") as mock:
            mcp_module.place_tpsl_order("BTC/USDT:USDT", "buy", 0.01, tp_price=90000.0, sl_price=80000.0)
            params = mock.call_args[0][1]
            assert params["tp_price"] == 90000.0
            assert params["sl_price"] == 80000.0
            assert params["symbol"] == "BTC/USDT:USDT"

    def test_place_tpsl_order_optional_prices(self, mcp_module):
        with patch.object(mcp_module._agent, "_execute_with_risk", return_value="ok") as mock:
            mcp_module.place_tpsl_order("BTC/USDT:USDT", "buy", 0.01, tp_price=90000.0)
            params = mock.call_args[0][1]
            assert "tp_price" in params
            assert "sl_price" not in params

    def test_cancel_order_no_risk_check(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock_et, \
             patch.object(mcp_module._agent, "_execute_with_risk") as mock_risk:
            mcp_module.cancel_order("spot", "order_123", "BTC/USDT")
            mock_et.assert_called_once()
            mock_risk.assert_not_called()

    def test_cancel_order_delegates_to_execute_tool(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.cancel_order("spot", "order_123", "BTC/USDT")
            mock.assert_called_once_with(
                "cancel_order",
                {"market": "spot", "order_id": "order_123", "symbol": "BTC/USDT"},
                mcp_module._clients,
            )


# ── analyze_and_trade ────────────────────────────────────────────────────────


class TestAnalyzeAndTrade:
    def test_delegates_to_mcp_chat(self, mcp_module):
        with patch.object(mcp_module._agent, "mcp_chat", return_value="executed") as mock:
            result = mcp_module.analyze_and_trade("buy 0.01 BTC")
            mock.assert_called_once_with("buy 0.01 BTC")
            assert result == "executed"

    def test_handles_missing_api_key(self, mcp_module):
        with patch.object(mcp_module._agent, "mcp_chat", side_effect=KeyError("ANTHROPIC_API_KEY")):
            result = mcp_module.analyze_and_trade("buy BTC")
            assert "ANTHROPIC_API_KEY" in result

    def test_handles_generic_error(self, mcp_module):
        with patch.object(mcp_module._agent, "mcp_chat", side_effect=RuntimeError("fail")):
            result = mcp_module.analyze_and_trade("buy BTC")
            assert "Error" in result


# ── CLI argument parsing ─────────────────────────────────────────────────────


class TestArgParsing:
    def test_default_is_stdio(self, mcp_module):
        args = mcp_module.parse_args([])
        assert args.http is False
        assert args.port == 8000

    def test_http_flag(self, mcp_module):
        args = mcp_module.parse_args(["--http"])
        assert args.http is True

    def test_custom_port(self, mcp_module):
        args = mcp_module.parse_args(["--http", "--port", "9000"])
        assert args.port == 9000
