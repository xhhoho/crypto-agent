# KuCoin Trading Agent v10 Implementation Plan — MCP Server

> **For agentic workers:** Use superpowers:executing-plans or superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** 把整个 Agent 暴露为标准 MCP 工具服务，外部 Agent（Claude Desktop、Claude Code 等）可直接调用交易功能。

**Architecture:** `mcp_server.py` (FastMCP, stdio) → `TradingAgent` → `KuCoinClient + RiskManager`

**Tech Stack:** Python 3.11+, `mcp>=1.0.0` (FastMCP), existing agent.py / kucoin_tools.py

**Spec:** `docs/superpowers/specs/2026-03-23-kucoin-trading-agent-v10-design.md`

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `requirements.txt` | Modify | 新增 `mcp>=1.0.0` |
| `mcp_server.py` | Create | FastMCP Server 入口，暴露低层 + 高层工具 |

---

## Task 1: 依赖安装

**Files:** `requirements.txt`

- [ ] **Step 1: 在 requirements.txt 末尾新增 mcp 依赖**

```
mcp>=1.0.0
```

- [ ] **Step 2: 安装依赖**

```bash
source .venv/bin/activate
pip install "mcp>=1.0.0"
```

期望输出：`Successfully installed mcp-x.x.x ...`

- [ ] **Step 3: 验证 mcp 可导入**

```bash
python -c "import mcp; print('mcp OK')"
```

期望输出：`mcp OK`

- [ ] **Step 4: Commit**

```bash
git add requirements.txt
git commit -m "feat: add mcp dependency for v10 MCP server"
```

---

## Task 2: 创建 mcp_server.py

**Files:** `mcp_server.py`

低层工具直接委托给 `execute_tool()`，高层工具走 `TradingAgent.chat()`，风控始终生效。

- [ ] **Step 1: 创建 mcp_server.py**

```python
"""KuCoin Trading Agent MCP Server.

Exposes the trading agent as an MCP tool service via stdio transport.
Two tiers:
  Low-level  — direct KuCoinClient operations (get_balance, place_order, …)
  High-level — analyze_and_trade(instruction) natural language routing

Run standalone:
    python mcp_server.py

Configure in Claude Desktop (~/.config/claude/claude_desktop_config.json):
    {
      "mcpServers": {
        "kucoin-trading": {
          "command": "python",
          "args": ["/absolute/path/to/crypto-agent/mcp_server.py"]
        }
      }
    }
"""

from __future__ import annotations

import os
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv()

from config import load_config
from agent import TradingAgent
from tools.kucoin_tools import execute_tool

# ── Initialise shared state ────────────────────────────────────────────────────

_config = load_config()
_agent = TradingAgent(_config)
_clients = _agent._kucoin_clients

mcp = FastMCP("kucoin-trading")

# ── Low-level tools ────────────────────────────────────────────────────────────

@mcp.tool()
def get_balance(market: str) -> str:
    """查询账户余额。market: 'spot' 或 'futures'"""
    return execute_tool("get_balance", {"market": market}, _clients)


@mcp.tool()
def get_ticker(market: str, symbol: str) -> str:
    """查询实时行情。market: spot/futures，symbol: BTC/USDT 或 BTC/USDT:USDT"""
    return execute_tool("get_ticker", {"market": market, "symbol": symbol}, _clients)


@mcp.tool()
def get_positions() -> str:
    """查询合约持仓（仅 futures）。"""
    return execute_tool("get_positions", {}, _clients)


@mcp.tool()
def place_order(
    market: str,
    symbol: str,
    side: str,
    order_type: str,
    amount: float,
    price: float | None = None,
) -> str:
    """下单。经过 RiskManager 风控检查。
    market: spot/futures, side: buy/sell, order_type: market/limit
    """
    params: dict = {
        "market": market, "symbol": symbol, "side": side,
        "order_type": order_type, "amount": amount,
    }
    if price is not None:
        params["price"] = price
    return _agent._execute_with_risk("place_order", params)


@mcp.tool()
def cancel_order(market: str, order_id: str, symbol: str) -> str:
    """撤单。"""
    return execute_tool(
        "cancel_order",
        {"market": market, "order_id": order_id, "symbol": symbol},
        _clients,
    )


@mcp.tool()
def list_open_orders(market: str) -> str:
    """查询所有未成交挂单。market: spot/futures"""
    return execute_tool("list_open_orders", {"market": market}, _clients)


@mcp.tool()
def get_fills(market: str, symbol: str | None = None, limit: int = 20) -> str:
    """查询成交记录。"""
    params: dict = {"market": market, "limit": limit}
    if symbol:
        params["symbol"] = symbol
    return execute_tool("get_fills", params, _clients)


@mcp.tool()
def get_account_overview(market: str) -> str:
    """查询账户概览（权益、可用保证金等）。"""
    return execute_tool("get_account_overview", {"market": market}, _clients)


@mcp.tool()
def get_risk_status() -> str:
    """查询风控状态：熔断器、当日亏损、连续亏损次数。"""
    return execute_tool("get_risk_status", {}, _clients)


# ── High-level tool ────────────────────────────────────────────────────────────

@mcp.tool()
def analyze_and_trade(instruction: str) -> str:
    """自然语言交易指令。Agent 自主决策、检查风控、执行操作并返回结果。
    例：'BTC 刚突破阻力位，帮我看看当前价格并考虑做多 0.01 张'
    """
    return _agent.chat(instruction)


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    mcp.run(transport="stdio")
```

- [ ] **Step 2: 验证语法**

```bash
python -m py_compile mcp_server.py && echo "OK"
```

期望输出：`OK`

- [ ] **Step 3: 验证 mcp_server 可导入（不启动 stdio loop）**

```bash
python -c "
import sys, types
# Patch mcp.run so it doesn't block
import mcp_server
print('mcp_server imported, tools:', [t for t in dir(mcp_server.mcp) if not t.startswith('_')])
"
```

期望：无报错，打印出 mcp_server 的属性

- [ ] **Step 4: Commit**

```bash
git add mcp_server.py
git commit -m "feat: v10 MCP server — low-level KuCoin tools + analyze_and_trade via FastMCP stdio"
```

---

## Task 3: 端到端验证

- [ ] **Step 1: 验证 stdio 模式可启动**

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"test","version":"0"}}}' \
  | timeout 3 python mcp_server.py || true
```

期望：输出包含 `"result"` 的 JSON（MCP initialize response），timeout 后退出

- [ ] **Step 2: Commit**

```bash
git commit -m "feat: v10 complete — KuCoin trading agent exposed as MCP tool server"
```

---

## v10 Success Criteria

- [ ] `pip install mcp` 成功
- [ ] `python -m py_compile mcp_server.py` 通过
- [ ] stdio initialize 返回有效 MCP JSON-RPC 响应
- [ ] 低层工具（get_balance 等）通过 `execute_tool` 委托，风控始终生效
- [ ] `analyze_and_trade` 走 `TradingAgent.chat()`，不绕过风控
- [ ] 不新增 agent 内部工具（MCP 是对外接口）
