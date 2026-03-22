# Design: KuCoin Trading Agent v10 — MCP Server

**Date:** 2026-03-23
**Status:** DRAFT

---

## Goal

把整个 Agent 暴露为标准 MCP 工具服务，其他 Agent（Claude Desktop、Claude Code、任意 MCP 客户端）可以调用。

---

## 暴露的工具层级

两个层级，调用方按需选择：

**低层（原子操作）** — 直接映射现有 KuCoinClient 方法：
- `get_balance`, `get_ticker`, `get_positions`
- `place_order`, `cancel_order`, `list_open_orders`
- `get_fills`, `get_account_overview`
- `get_risk_status`

**高层（自然语言）**：
- `analyze_and_trade(instruction: str)` — 传入自然语言，Agent 自主决策执行
  - 例：`"BTC 刚突破阻力位，考虑做多 0.01"`
  - Agent 会查当前价格、检查风控、确认后执行

---

## Architecture

```
外部 Agent / Claude Desktop
    ↓ MCP 协议
mcp_server.py (FastMCP)
    ↓
TradingAgent（复用现有 agent.py 逻辑）
    ↓
KuCoinClient + RiskManager + Notifier
```

---

## 关键设计决策

**认证**：MCP Server 运行在本地（stdio 模式），不需要 HTTP auth。如需远程访问，用 SSH 隧道。

**安全**：`place_order` 等破坏性工具仍需经过 RiskManager，外部调用不绕过风控。

**`analyze_and_trade`**：内部启动一次 TradingAgent.chat()，把结果返回给调用方。风控仍然生效。

**运行方式**：stdio 模式（标准 MCP 协议），配置在 Claude Desktop 的 `claude_desktop_config.json`。

---

## 依赖

```
mcp>=1.0.0   # Anthropic 官方 MCP Python SDK
```

---

## 新增文件

- `mcp_server.py` — MCP Server 入口

## 不新增 agent tools

MCP Server 是对外暴露的接口，不是 Agent 内部工具。

---

## Claude Desktop 配置示例

```json
{
  "mcpServers": {
    "kucoin-trading": {
      "command": "python",
      "args": ["/path/to/crypto-agent/mcp_server.py"],
      "env": {}
    }
  }
}
```
