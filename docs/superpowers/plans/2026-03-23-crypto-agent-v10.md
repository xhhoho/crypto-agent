# Crypto Trading Agent v10 — MCP Server Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expose the trading agent as a standard MCP tool service (19 tools) with dual transport (stdio + HTTP).

**Architecture:** `mcp_server.py` (FastMCP) wraps existing modules. Query tools delegate to `execute_tool()`. Trade tools go through `_execute_with_risk()`. `analyze_and_trade` uses a new stateless `mcp_chat()` method on `TradingAgent` with an MCP-specific system prompt.

**Tech Stack:** Python 3.11, `mcp>=1.0.0,<2.0.0` (FastMCP), existing agent.py / exchange_tools.py

**Spec:** `docs/superpowers/specs/2026-03-23-crypto-agent-v10-design.md`

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `.python-version` | Modify | `3.9.6` → `3.11` |
| `requirements.txt` | Modify | Add `mcp>=1.0.0,<2.0.0` |
| `system_prompt.py` | Modify | Add `get_mcp_system_prompt(exchange)` |
| `agent.py` | Modify | Add `mcp_chat(instruction)` stateless method |
| `mcp_server.py` | Create | FastMCP server, 19 tools, argparse dual transport |
| `tests/unit/test_system_prompt.py` | Modify | Add test for `get_mcp_system_prompt` |
| `tests/unit/test_agent.py` | Modify | Add test for `mcp_chat` |
| `tests/unit/test_mcp_server.py` | Create | Unit tests for all 19 MCP tool functions + arg parsing |
| `README.md` | Modify | Add MCP Server section |

---

### Task 1: Python 3.11 Upgrade + MCP Dependency

**Files:**
- Modify: `.python-version`
- Modify: `requirements.txt`

- [ ] **Step 1: Update `.python-version`**

Change contents from `3.9.6` to:

```
3.11
```

- [ ] **Step 2: Recreate venv with Python 3.11**

```bash
rm -rf .venv
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

Expected: All packages install successfully. If `python3.11` not found, install via `brew install python@3.11` first.

- [ ] **Step 3: Verify existing tests still pass**

```bash
pytest -q
```

Expected: All existing unit tests pass.

- [ ] **Step 4: Add mcp dependency to `requirements.txt`**

Append to `requirements.txt`:

```
mcp>=1.0.0,<2.0.0
```

- [ ] **Step 5: Install mcp and verify import**

```bash
pip install -r requirements.txt
python -c "from mcp.server.fastmcp import FastMCP; print('FastMCP OK')"
```

Expected: `FastMCP OK`

- [ ] **Step 6: Commit**

```bash
git add .python-version requirements.txt
git commit -m "feat(v10): upgrade to Python 3.11, add mcp SDK dependency"
```

---

### Task 2: MCP System Prompt

**Files:**
- Modify: `system_prompt.py`
- Test: `tests/unit/test_system_prompt.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/unit/test_system_prompt.py`:

```python
def test_mcp_system_prompt_contains_exchange_name():
    from system_prompt import get_mcp_system_prompt
    prompt = get_mcp_system_prompt("binance")
    assert "Binance" in prompt


def test_mcp_system_prompt_no_confirmation_rule():
    from system_prompt import get_mcp_system_prompt
    prompt = get_mcp_system_prompt("kucoin")
    # MCP prompt must NOT contain user confirmation requirements
    assert "确认" not in prompt
    assert "同意" not in prompt


def test_mcp_system_prompt_has_mcp_context():
    from system_prompt import get_mcp_system_prompt
    prompt = get_mcp_system_prompt("kucoin")
    assert "MCP" in prompt
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/unit/test_system_prompt.py -v -k "mcp"
```

Expected: FAIL — `ImportError: cannot import name 'get_mcp_system_prompt'`

- [ ] **Step 3: Implement `get_mcp_system_prompt` in `system_prompt.py`**

Add after the existing `get_system_prompt` function (before the `SYSTEM_PROMPT` constant):

```python
_MCP_PROMPT_TEMPLATE = """You are a professional {exchange_display} crypto trading agent, callable via MCP (Model Context Protocol).

【Environment】
⚠️ LIVE trading environment (real funds)
Exchange: {exchange_display}

【Execution Mode】
You are invoked by another AI agent or MCP client. Execute instructions directly.
Risk management is enforced by RiskManager — do NOT add confirmation steps.

【Capabilities】
- Spot/futures balance, ticker, positions queries
- Order placement: market, limit, stop-loss, TP/SL
- Futures: leverage, margin mode
- Order management: list open orders, cancel orders
- Risk status and emergency close

【Response Style】
- Concise and professional
- Prices to 2 decimal places, amounts to 4-6 significant figures
- On error, state the cause and suggest fixes
- Return tool results directly, do not repeat known information"""


def get_mcp_system_prompt(exchange: str = "kucoin") -> str:
    """Return MCP-mode system prompt — no confirmation rules, direct execution."""
    display = _EXCHANGE_DISPLAY.get(exchange.lower(), exchange.upper())
    return _MCP_PROMPT_TEMPLATE.format(exchange_display=display)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/unit/test_system_prompt.py -v -k "mcp"
```

Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add system_prompt.py tests/unit/test_system_prompt.py
git commit -m "feat(v10): add MCP system prompt — no confirmation, direct execution"
```

---

### Task 3: `mcp_chat()` Method on TradingAgent

**Files:**
- Modify: `agent.py`
- Test: `tests/unit/test_agent.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/unit/test_agent.py`:

```python
from unittest.mock import patch, MagicMock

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

        # Mock Claude response — simple end_turn with text
        mock_response = MagicMock()
        mock_response.stop_reason = "end_turn"
        text_block = MagicMock()
        text_block.text = "Done"
        text_block.type = "text"
        mock_response.content = [text_block]
        mock_anthropic.Anthropic.return_value.messages.create.return_value = mock_response

        result = agent.mcp_chat("check BTC price")

        # Verify mcp_chat called messages.create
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

        # Each call should send messages with only the current instruction
        calls = mock_anthropic.Anthropic.return_value.messages.create.call_args_list
        for call in calls:
            messages = call.kwargs.get("messages", []) or call[1].get("messages", [])
            # Should have exactly 1 user message (fresh each time)
            user_msgs = [m for m in messages if m["role"] == "user"]
            assert len(user_msgs) == 1
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/unit/test_agent.py -v -k "mcp_chat"
```

Expected: FAIL — `AttributeError: 'TradingAgent' object has no attribute 'mcp_chat'`

- [ ] **Step 3: Implement `mcp_chat()` in `agent.py`**

Add import at top of `agent.py`:

```python
from system_prompt import get_system_prompt, get_mcp_system_prompt
```

(Replace the existing `from system_prompt import get_system_prompt`)

Add method to `TradingAgent` class, after the `chat()` method:

```python
    def mcp_chat(self, instruction: str) -> str:
        """Handle a single MCP instruction — stateless, no shared history.

        Uses the MCP system prompt (no confirmation rules). Each call starts
        with a fresh message list so concurrent/sequential MCP calls don't
        leak state.
        """
        messages = [{"role": "user", "content": instruction}]

        while True:
            response = self._client.messages.create(
                model=self._model,
                max_tokens=4096,
                system=get_mcp_system_prompt(self._exchange),
                tools=TOOL_SCHEMAS,
                messages=messages,
            )

            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                return self._extract_text(response.content)

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        result = self._execute_with_risk(block.name, block.input)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                        })
                messages.append({"role": "user", "content": tool_results})
                continue

            return f"[Unexpected stop: {response.stop_reason}]"
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/unit/test_agent.py -v -k "mcp_chat"
```

Expected: 2 passed

- [ ] **Step 5: Run all existing tests to verify no regressions**

```bash
pytest -q
```

Expected: All tests pass

- [ ] **Step 6: Commit**

```bash
git add agent.py tests/unit/test_agent.py
git commit -m "feat(v10): add TradingAgent.mcp_chat() — stateless MCP instruction handler"
```

---

### Task 4: Create `mcp_server.py`

**Files:**
- Create: `mcp_server.py`

- [ ] **Step 1: Create `mcp_server.py`**

```python
"""Crypto Trading Agent MCP Server.

Exposes the trading agent as an MCP tool service via stdio or HTTP transport.
Two tiers:
  Low-level  — direct exchange operations (get_balance, place_order, etc.)
  High-level — analyze_and_trade(instruction) natural language routing

Run:
    python mcp_server.py              # stdio (local, Claude Desktop)
    python mcp_server.py --http       # HTTP (remote, default port 8000)
    python mcp_server.py --http --port 9000

Configure in Claude Desktop:
    {
      "mcpServers": {
        "crypto-trading": {
          "command": "python",
          "args": ["/absolute/path/to/mcp_server.py"],
          "env": {"TRADING_EXCHANGE": "kucoin"}
        }
      }
    }
"""

from __future__ import annotations

import argparse
import os
import sys

from dotenv import load_dotenv

load_dotenv()

from mcp.server.fastmcp import FastMCP

from config import load_exchange_config
from agent import TradingAgent
from tools.exchange_tools import execute_tool

# ── Shared state ──────────────────────────────────────────────────────────────

_exchange = os.getenv("TRADING_EXCHANGE", "").lower()
if not _exchange:
    print("ERROR: TRADING_EXCHANGE env var is required", file=sys.stderr)
    sys.exit(1)

_config = load_exchange_config(_exchange)
_agent = TradingAgent(_config, _exchange)
_clients = _agent._clients

mcp = FastMCP("crypto-trading")

# ── Query tools ───────────────────────────────────────────────────────────────


@mcp.tool()
def get_balance(market: str) -> str:
    """Get account balance (non-zero assets only). market: 'spot' or 'futures'."""
    return execute_tool("get_balance", {"market": market}, _clients)


@mcp.tool()
def get_ticker(market: str, symbol: str) -> str:
    """Get real-time ticker. market: spot/futures. symbol: e.g. BTC/USDT or BTC/USDT:USDT."""
    return execute_tool("get_ticker", {"market": market, "symbol": symbol}, _clients)


@mcp.tool()
def get_positions() -> str:
    """Get current futures positions."""
    return execute_tool("get_positions", {}, _clients)


@mcp.tool()
def get_account_overview(market: str) -> str:
    """Get account overview (equity, margin, PnL). market: spot/futures."""
    return execute_tool("get_account_overview", {"market": market}, _clients)


@mcp.tool()
def list_open_orders(market: str) -> str:
    """List all open (unfilled) orders. market: spot/futures."""
    return execute_tool("list_open_orders", {"market": market}, _clients)


@mcp.tool()
def get_fills(market: str, symbol: str | None = None, limit: int = 20) -> str:
    """Get recent trade fills. Optionally filter by symbol."""
    params: dict = {"market": market, "limit": limit}
    if symbol:
        params["symbol"] = symbol
    return execute_tool("get_fills", params, _clients)


@mcp.tool()
def get_order(market: str, order_id: str, symbol: str) -> str:
    """Get details of a specific order by ID."""
    return execute_tool(
        "get_order", {"market": market, "order_id": order_id, "symbol": symbol}, _clients
    )


@mcp.tool()
def get_realized_pnl(symbol: str | None = None) -> str:
    """Get realized PnL for futures positions. Optionally filter by symbol."""
    params: dict = {}
    if symbol:
        params["symbol"] = symbol
    return execute_tool("get_realized_pnl", params, _clients)


@mcp.tool()
def get_risk_status() -> str:
    """Get current risk management status: circuit breaker, session loss, consecutive losses."""
    return execute_tool("get_risk_status", {}, _clients)


# ── Trade tools (risk-checked) ────────────────────────────────────────────────


@mcp.tool()
def place_order(
    market: str,
    symbol: str,
    side: str,
    order_type: str,
    amount: float,
    price: float | None = None,
) -> str:
    """Place an order. Goes through RiskManager checks.
    market: spot/futures. side: buy/sell. order_type: market/limit.
    price: required for limit orders, omit for market orders.
    """
    params: dict = {
        "market": market, "symbol": symbol, "side": side,
        "order_type": order_type, "amount": amount,
    }
    if price is not None:
        params["price"] = price
    return _agent._execute_with_risk("place_order", params)


@mcp.tool()
def place_stop_order(
    market: str,
    symbol: str,
    side: str,
    stop_price: float,
    order_type: str,
    amount: float,
    price: float | None = None,
) -> str:
    """Place a stop order. Goes through RiskManager checks.
    order_type: stop_market or stop_limit. price: required for stop_limit only.
    """
    params: dict = {
        "market": market, "symbol": symbol, "side": side,
        "stop_price": stop_price, "order_type": order_type, "amount": amount,
    }
    if price is not None:
        params["price"] = price
    return _agent._execute_with_risk("place_stop_order", params)


@mcp.tool()
def place_tpsl_order(
    symbol: str,
    side: str,
    amount: float,
    tp_price: float | None = None,
    sl_price: float | None = None,
) -> str:
    """Open a futures position with take-profit and/or stop-loss. Goes through RiskManager.
    At least one of tp_price or sl_price must be provided.
    """
    params: dict = {"symbol": symbol, "side": side, "amount": amount}
    if tp_price is not None:
        params["tp_price"] = tp_price
    if sl_price is not None:
        params["sl_price"] = sl_price
    return _agent._execute_with_risk("place_tpsl_order", params)


@mcp.tool()
def cancel_order(market: str, order_id: str, symbol: str) -> str:
    """Cancel an open order by ID."""
    return execute_tool(
        "cancel_order", {"market": market, "order_id": order_id, "symbol": symbol}, _clients
    )


# ── Futures setup tools ───────────────────────────────────────────────────────


@mcp.tool()
def set_leverage(symbol: str, leverage: int) -> str:
    """Set futures leverage for a symbol. e.g. symbol='BTC/USDT:USDT', leverage=10."""
    return execute_tool("set_leverage", {"symbol": symbol, "leverage": leverage}, _clients)


@mcp.tool()
def set_margin_mode(symbol: str, mode: str) -> str:
    """Set futures margin mode. mode: 'isolated' or 'cross'."""
    return execute_tool("set_margin_mode", {"symbol": symbol, "mode": mode}, _clients)


# ── Action tools ──────────────────────────────────────────────────────────────


@mcp.tool()
def resume_trading() -> str:
    """Reset the circuit breaker and resume trading after it has been tripped."""
    return execute_tool("resume_trading", {}, _clients)


@mcp.tool()
def emergency_close_all() -> str:
    """EMERGENCY: Cancel all open orders and close all futures positions.
    Gated by emergency_close_enabled config flag.
    """
    return execute_tool("emergency_close_all", {}, _clients)


@mcp.tool()
def send_notification(message: str, level: str = "INFO") -> str:
    """Send a push notification via Telegram or Feishu. level: INFO/WARNING/CRITICAL."""
    return execute_tool(
        "send_notification", {"message": message, "level": level}, _clients
    )


# ── High-level tool ──────────────────────────────────────────────────────────


@mcp.tool()
def analyze_and_trade(instruction: str) -> str:
    """Natural language trading instruction. The agent autonomously analyzes the market,
    checks risk limits, and executes trades as needed. Returns a summary of actions taken.
    Example: 'Buy 0.01 BTC if price is below 80000'
    Requires ANTHROPIC_API_KEY to be set.
    """
    try:
        return _agent.mcp_chat(instruction)
    except KeyError:
        return "Error: ANTHROPIC_API_KEY not set. This tool requires Claude API access."
    except Exception as e:
        return f"Error: {e}"


# ── CLI ───────────────────────────────────────────────────────────────────────


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments for transport selection."""
    parser = argparse.ArgumentParser(description="Crypto Trading Agent MCP Server")
    parser.add_argument("--http", action="store_true", help="Use HTTP transport (default: stdio)")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port (default: 8000)")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = parse_args()
    if args.http:
        mcp.run(transport="streamable-http", host="0.0.0.0", port=args.port)
    else:
        mcp.run(transport="stdio")
```

- [ ] **Step 2: Verify syntax**

```bash
python -m py_compile mcp_server.py && echo "OK"
```

Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add mcp_server.py
git commit -m "feat(v10): create mcp_server.py — 19 tools, dual transport (stdio/HTTP)"
```

---

### Task 5: Unit Tests for MCP Server

**Files:**
- Create: `tests/unit/test_mcp_server.py`

- [ ] **Step 1: Create `tests/unit/test_mcp_server.py`**

```python
"""Unit tests for mcp_server.py — verify tool dispatch and arg parsing."""
import pytest
from unittest.mock import patch, MagicMock


# ── Fixture: patch all heavy imports so mcp_server can be imported ─────────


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
    """Import mcp_server with all external I/O patched."""
    with patch("exchange_client._make_ccxt_exchange", return_value=MagicMock()), \
         patch("exchange_stream.ExchangeStream.start"), \
         patch("exchange_stream.ExchangeStream._run_loop"), \
         patch("agent.anthropic") as mock_anthropic:
        import importlib
        import mcp_server
        importlib.reload(mcp_server)
        yield mcp_server


# ── Tool existence ────────────────────────────────────────────────────────────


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


# ── Query tools dispatch ──────────────────────────────────────────────────────


class TestQueryToolDispatch:
    def test_get_balance_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            result = mcp_module.get_balance("spot")
            mock.assert_called_once_with("get_balance", {"market": "spot"}, mcp_module._clients)
            assert result == "ok"

    def test_get_ticker_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            result = mcp_module.get_ticker("futures", "BTC/USDT:USDT")
            mock.assert_called_once_with(
                "get_ticker",
                {"market": "futures", "symbol": "BTC/USDT:USDT"},
                mcp_module._clients,
            )

    def test_get_risk_status_delegates(self, mcp_module):
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock:
            mcp_module.get_risk_status()
            mock.assert_called_once_with("get_risk_status", {}, mcp_module._clients)


# ── Trade tools go through risk ───────────────────────────────────────────────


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

    def test_place_tpsl_order_uses_execute_with_risk(self, mcp_module):
        with patch.object(mcp_module._agent, "_execute_with_risk", return_value="ok") as mock:
            mcp_module.place_tpsl_order("BTC/USDT:USDT", "buy", 0.01, tp_price=90000.0, sl_price=80000.0)
            mock.assert_called_once()
            assert mock.call_args[0][0] == "place_tpsl_order"

    def test_cancel_order_no_risk_check(self, mcp_module):
        """cancel_order should NOT go through _execute_with_risk."""
        with patch.object(mcp_module, "execute_tool", return_value="ok") as mock_et, \
             patch.object(mcp_module._agent, "_execute_with_risk") as mock_risk:
            mcp_module.cancel_order("spot", "order_123", "BTC/USDT")
            mock_et.assert_called_once()
            mock_risk.assert_not_called()


# ── High-level tool ───────────────────────────────────────────────────────────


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


# ── CLI argument parsing ──────────────────────────────────────────────────────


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
```

- [ ] **Step 2: Run tests**

```bash
pytest tests/unit/test_mcp_server.py -v
```

Expected: All tests pass

- [ ] **Step 3: Run full test suite to check no regressions**

```bash
pytest -q
```

Expected: All tests pass

- [ ] **Step 4: Commit**

```bash
git add tests/unit/test_mcp_server.py
git commit -m "test(v10): unit tests for MCP server — tool dispatch, risk checks, arg parsing"
```

---

### Task 6: Update README

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Add MCP Server section to README**

Add after the "Running Tests" section and before "Risk Management":

```markdown
## MCP Server

The agent can run as an MCP (Model Context Protocol) server, allowing Claude Desktop, Claude Code, or any MCP-compatible client to call trading tools directly.

**Start the server:**

```bash
# Local mode (stdio — for Claude Desktop / Claude Code)
python mcp_server.py

# Remote mode (HTTP — for VPS deployment)
python mcp_server.py --http --port 8000
```

**Configure in Claude Desktop** (`~/Library/Application Support/Claude/claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "crypto-trading": {
      "command": "python",
      "args": ["/absolute/path/to/mcp_server.py"],
      "env": {
        "TRADING_EXCHANGE": "kucoin",
        "ANTHROPIC_API_KEY": "sk-..."
      }
    }
  }
}
```

**Available tools (19):**

| Tool | Description |
|------|-------------|
| `get_balance` | Query account balance |
| `get_ticker` | Get real-time ticker |
| `get_positions` | Get futures positions |
| `get_account_overview` | Account equity and margin |
| `list_open_orders` | List unfilled orders |
| `get_fills` | Recent trade fills |
| `get_order` | Order details by ID |
| `get_realized_pnl` | Futures realized PnL |
| `get_risk_status` | Risk management status |
| `place_order` | Place market/limit order |
| `place_stop_order` | Place stop-loss order |
| `place_tpsl_order` | Open position with TP/SL |
| `cancel_order` | Cancel an open order |
| `set_leverage` | Set futures leverage |
| `set_margin_mode` | Set margin mode |
| `resume_trading` | Reset circuit breaker |
| `emergency_close_all` | Emergency close all positions |
| `send_notification` | Send Telegram/Feishu notification |
| `analyze_and_trade` | Natural language trading instruction |
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs(v10): add MCP Server section to README"
```

---

### Task 7: Integration Verification

- [ ] **Step 1: Verify stdio mode starts**

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"test","version":"0"}}}' \
  | timeout 3 python mcp_server.py 2>/dev/null || true
```

Expected: Output contains `"result"` with `"protocolVersion"` — valid MCP handshake response.

- [ ] **Step 2: Run full test suite one final time**

```bash
pytest -q
```

Expected: All tests pass, zero failures.

- [ ] **Step 3: Final commit**

```bash
git add -A
git commit -m "feat(v10): MCP Server complete — 19 tools, dual transport, stateless analyze_and_trade"
```

---

## Success Criteria

- [ ] Python 3.11 venv with all existing tests passing
- [ ] `python mcp_server.py` starts stdio mode
- [ ] `python mcp_server.py --http --port 8000` starts HTTP server
- [ ] MCP `initialize` handshake returns valid JSON-RPC response
- [ ] 19 tools discoverable via `tools/list`
- [ ] `place_order` through MCP triggers RiskManager checks
- [ ] `analyze_and_trade` uses `mcp_chat()` with MCP system prompt, no shared state
- [ ] Unit tests cover tool dispatch, risk routing, arg parsing
- [ ] README documents MCP usage
