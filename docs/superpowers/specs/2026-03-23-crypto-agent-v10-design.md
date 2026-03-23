# Design: Crypto Trading Agent v10 — MCP Server

**Date:** 2026-03-23
**Status:** APPROVED

---

## Goal

Expose the trading agent as a standard MCP (Model Context Protocol) tool service. Any MCP-compatible client — Claude Desktop, Claude Code, Cursor, or custom agents — can call trading functions directly.

---

## Scope

**In scope:**
- `mcp_server.py` — FastMCP server with 12 core tools + `analyze_and_trade`
- Dual transport: stdio (local) and streamable-http (remote), selected via CLI args
- MCP-specific system prompt variant (skip confirmation, direct execution)
- Unit tests for tool dispatch and argument parsing
- English tool descriptions for MCP ecosystem compatibility

**Out of scope:**
- MCP Resource and Prompt primitives (YAGNI — add when needed)
- HTTP authentication (rely on network-level controls: firewall / VPN / SSH tunnel)
- Changes to existing `exchange_tools.py` or `agent.py` internals

---

## Architecture

```
Claude Desktop / Claude Code / any MCP client
    ↓ MCP protocol (stdio or HTTP)
mcp_server.py (FastMCP)
    ├── 12 core Tools  →  execute_tool()  →  ExchangeClient
    ├── analyze_and_trade  →  TradingAgent.chat()
    └── place_order etc  →  _execute_with_risk()  →  RiskManager  →  ExchangeClient
```

**Key points:**
- `mcp_server.py` is the only new file; all existing modules are reused
- All order tools go through `_execute_with_risk()` — risk management cannot be bypassed
- `analyze_and_trade` delegates to `TradingAgent.chat()`, which has full risk checks internally
- Query tools delegate directly to `execute_tool()` — no risk checks needed

---

## Exposed Tools (12 + 1)

| Tool | Type | Risk Check |
|------|------|------------|
| `get_balance` | Query | No |
| `get_ticker` | Query | No |
| `get_positions` | Query | No |
| `get_account_overview` | Query | No |
| `list_open_orders` | Query | No |
| `get_fills` | Query | No |
| `get_risk_status` | Query | No |
| `place_order` | Trade | RiskManager |
| `cancel_order` | Trade | No |
| `place_stop_order` | Trade | RiskManager |
| `emergency_close_all` | Trade | RiskManager |
| `send_notification` | Action | Rate limit |
| `analyze_and_trade` | High-level | Full risk chain |

All tool descriptions are in English for MCP ecosystem compatibility.

---

## Transport & Configuration

**Dual-mode startup:**

```bash
# Local mode (Claude Desktop / Claude Code subprocess)
python mcp_server.py

# Remote mode (VPS deployment)
python mcp_server.py --http --port 8000
```

Implementation: `argparse` parses CLI args, passes transport type to `mcp.run()`.

**Client configuration — local (stdio):**

```json
{
  "mcpServers": {
    "crypto-trading": {
      "command": "python",
      "args": ["/path/to/mcp_server.py"],
      "env": { "TRADING_EXCHANGE": "kucoin" }
    }
  }
}
```

**Client configuration — remote (HTTP):**

```json
{
  "mcpServers": {
    "crypto-trading": {
      "url": "http://your-server:8000/mcp"
    }
  }
}
```

**Authentication:** Not implemented in v10. Rely on network-level controls (firewall, VPN, SSH tunnel). Auth is a future enhancement.

---

## Security Model

1. **Risk management cannot be bypassed** — `place_order`, `place_stop_order`, `emergency_close_all` all go through `_execute_with_risk()`. MCP callers and CLI users are subject to the same RiskManager constraints.

2. **No confirmation step** — MCP callers are treated as authorized agents. No interactive confirmation is required. RiskManager is the sole guardrail.

3. **MCP system prompt variant** — `system_prompt.py` gets a new function `get_mcp_system_prompt(exchange)`:
   - Removes "must confirm with user before executing" safety rules
   - Adds "you are called by another agent via MCP, execute instructions directly, risk management is handled by RiskManager"
   - Used only by `analyze_and_trade` internally

---

## Error Handling

- Tool execution failure → returns error string (consistent with existing `exchange_tools.py`), never raises
- Risk blocked → returns `"Risk blocked: ..."` string
- Exchange API error → returns specific error message
- MCP protocol errors (missing params, etc.) → handled by FastMCP framework

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `mcp_server.py` | Create | FastMCP server, 13 tools, argparse dual transport |
| `system_prompt.py` | Modify | Add `get_mcp_system_prompt(exchange)` |
| `requirements.txt` | Modify | Add `mcp>=1.0.0` |
| `tests/unit/test_mcp_server.py` | Create | Unit tests for tool dispatch and arg parsing |
| `README.md` | Modify | Add MCP Server usage section |

**No changes to:** `agent.py`, `exchange_client.py`, `exchange_tools.py`, `risk_manager.py`, or other existing files.

---

## Testing Strategy

**Unit tests (`tests/unit/test_mcp_server.py`):**
- Verify all 13 MCP tool functions exist and are callable
- Mock `execute_tool` and `_execute_with_risk`, verify correct argument passing
- Verify query tools do not go through risk checks; trade tools do
- Verify `analyze_and_trade` delegates to `TradingAgent.chat()`
- Verify CLI argument parsing (`--http`, `--port`)

**Manual integration tests:**
- stdio: send JSON-RPC `initialize` request, verify valid response
- HTTP: `curl` to verify server starts and responds

**Not tested:**
- FastMCP framework internals (third-party responsibility)
- ExchangeClient / RiskManager (already have independent test suites)

---

## Dependencies

```
mcp>=1.0.0   # Anthropic official MCP Python SDK (includes FastMCP)
```

---

## Success Criteria

- `python mcp_server.py` starts in stdio mode without errors
- `python mcp_server.py --http --port 8000` starts HTTP server
- MCP `initialize` handshake returns valid JSON-RPC response
- All 13 tools discoverable via `tools/list`
- `place_order` through MCP triggers RiskManager checks
- `analyze_and_trade` routes through `TradingAgent.chat()` with MCP system prompt
- Unit tests pass with full coverage of tool dispatch logic
