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
