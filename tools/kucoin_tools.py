"""KuCoin tool schemas and handlers for Claude API tool use."""

import warnings
from kucoin_client import KuCoinClient  # imports ccxt with warning suppressed

with warnings.catch_warnings():
    warnings.filterwarnings("ignore", message="urllib3 v2 only supports OpenSSL")
    import ccxt

# ── Tool Schemas ──────────────────────────────────────────────────────────────

TOOL_SCHEMAS = [
    {
        "name": "get_balance",
        "description": "查询账户余额，只返回非零资产。",
        "input_schema": {
            "type": "object",
            "properties": {
                "market": {
                    "type": "string",
                    "enum": ["spot", "futures"],
                    "description": "查询现货(spot)或合约(futures)账户",
                }
            },
            "required": ["market"],
        },
    },
    {
        "name": "get_ticker",
        "description": (
            "查询某交易对的实时行情，返回买一价、卖一价、最新价、成交量。"
            "现货格式: BTC/USDT；合约格式: BTC/USDT:USDT"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "market": {
                    "type": "string",
                    "enum": ["spot", "futures"],
                },
                "symbol": {
                    "type": "string",
                    "description": "交易对符号，现货如 BTC/USDT，合约如 BTC/USDT:USDT",
                },
            },
            "required": ["market", "symbol"],
        },
    },
    {
        "name": "get_positions",
        "description": "查询合约当前持仓。无持仓时返回空列表。仅合约账户可用。",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "place_order",
        "description": (
            "下单。市价单不需要 price；限价单必须提供 price。"
            "【重要】调用此工具前必须向用户确认操作细节并得到明确同意。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "market": {
                    "type": "string",
                    "enum": ["spot", "futures"],
                },
                "symbol": {
                    "type": "string",
                    "description": "交易对，现货如 BTC/USDT，合约如 BTC/USDT:USDT",
                },
                "side": {
                    "type": "string",
                    "enum": ["buy", "sell"],
                    "description": "买入(buy)或卖出(sell)",
                },
                "order_type": {
                    "type": "string",
                    "enum": ["market", "limit"],
                    "description": "市价单(market)或限价单(limit)",
                },
                "amount": {
                    "type": "number",
                    "description": "下单数量，以基础货币计（如 BTC 数量）",
                },
                "price": {
                    "type": "number",
                    "description": "限价单价格，市价单不填",
                },
            },
            "required": ["market", "symbol", "side", "order_type", "amount"],
        },
    },
    {
        "name": "cancel_order",
        "description": (
            "撤销挂单。"
            "【重要】调用此工具前必须向用户确认操作细节并得到明确同意。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "market": {
                    "type": "string",
                    "enum": ["spot", "futures"],
                },
                "order_id": {
                    "type": "string",
                    "description": "订单 ID，由 place_order 返回",
                },
                "symbol": {
                    "type": "string",
                    "description": "交易对，KuCoin 撤单必须提供",
                },
            },
            "required": ["market", "order_id", "symbol"],
        },
    },
]


# ── Tool Handlers ─────────────────────────────────────────────────────────────
# Each handler receives (clients: dict, tool_input: dict) and returns a string.
# clients = {"spot": KuCoinClient, "futures": KuCoinClient}
# Errors are caught and returned as descriptive strings — never raised.


def handle_get_balance(clients: dict, tool_input: dict) -> str:
    market = tool_input["market"]
    try:
        result = clients[market].get_balance()
        if not result:
            return "账户暂无资产"
        lines = [
            f"{asset}: 可用 {info['free']}, 冻结 {info['used']}, 总计 {info['total']}"
            for asset, info in result.items()
        ]
        return "\n".join(lines)
    except ccxt.AuthenticationError:
        return "错误：API 认证失败，请检查 .env 中的密钥配置"
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败，请重试（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_get_ticker(clients: dict, tool_input: dict) -> str:
    market = tool_input["market"]
    symbol = tool_input["symbol"]
    try:
        t = clients[market].get_ticker(symbol)
        return (
            f"{symbol} 行情\n"
            f"  最新价: {t['last']}\n"
            f"  买一价: {t['bid']}\n"
            f"  卖一价: {t['ask']}\n"
            f"  24h 成交量: {t.get('baseVolume', 'N/A')}"
        )
    except ccxt.BadSymbol:
        hint = "BTC/USDT:USDT" if market == "futures" else "BTC/USDT"
        return f"错误：交易对格式不正确，{market} 格式示例：{hint}"
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败，请重试（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_get_positions(clients: dict, tool_input: dict) -> str:
    try:
        positions = clients["futures"].get_positions()
        if not positions:
            return "当前无持仓"
        lines = [
            f"{p.get('symbol')} {p.get('side')} "
            f"数量:{p.get('contracts')} 开仓价:{p.get('entryPrice')} "
            f"浮盈:{p.get('unrealizedPnl', 'N/A')}"
            for p in positions
        ]
        return "\n".join(lines)
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败，请重试（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_place_order(clients: dict, tool_input: dict) -> str:
    market = tool_input["market"]
    symbol = tool_input["symbol"]
    side = tool_input["side"]
    order_type = tool_input["order_type"]
    amount = tool_input["amount"]
    price = tool_input.get("price")
    try:
        result = clients[market].place_order(symbol, side, order_type, amount, price)
        price_str = f"价格 {result['price']}" if result.get("price") else "市价"
        return (
            f"下单成功\n"
            f"  订单号: {result['order_id']}\n"
            f"  {symbol} {side} {order_type} 数量:{result['amount']} {price_str}\n"
            f"  状态: {result['status']}"
        )
    except ccxt.InsufficientFunds:
        return "错误：账户余额不足，请减少下单数量或充值"
    except ccxt.BadSymbol:
        return "错误：交易对格式不正确，请检查 symbol 格式"
    except ValueError as e:
        return f"错误：参数有误 — {e}"
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败，请重试（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_cancel_order(clients: dict, tool_input: dict) -> str:
    market = tool_input["market"]
    order_id = tool_input["order_id"]
    symbol = tool_input["symbol"]
    try:
        clients[market].cancel_order(order_id, symbol)
        return f"撤单成功，订单号 {order_id} 已取消"
    except ccxt.OrderNotFound:
        return f"错误：订单 {order_id} 不存在或已成交/已撤销"
    except ccxt.InvalidOrder:
        return f"错误：订单 {order_id} 已成交，无法撤销"
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败，请重试（{e}）"
    except Exception as e:
        return f"错误：{e}"


# ── Handler Dispatch Map ──────────────────────────────────────────────────────

TOOL_HANDLERS = {
    "get_balance": handle_get_balance,
    "get_ticker": handle_get_ticker,
    "get_positions": handle_get_positions,
    "place_order": handle_place_order,
    "cancel_order": handle_cancel_order,
}


def execute_tool(tool_name: str, tool_input: dict, clients: dict) -> str:
    """Dispatch a tool call to the appropriate handler.

    Returns a string result to feed back to Claude as tool_result content.
    """
    handler = TOOL_HANDLERS.get(tool_name)
    if handler is None:
        return f"错误：未知工具 {tool_name!r}"
    return handler(clients, tool_input)
