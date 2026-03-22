"""Exchange tool schemas and handlers for Claude API tool use."""

import warnings
from exchange_client import ExchangeClient  # imports ccxt with warning suppressed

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
                    "description": "交易对，撤单必须提供",
                },
            },
            "required": ["market", "order_id", "symbol"],
        },
    },
    {
        "name": "list_open_orders",
        "description": "查询当前挂单（未成交订单）列表。可按交易对过滤。",
        "input_schema": {
            "type": "object",
            "properties": {
                "market": {
                    "type": "string",
                    "enum": ["spot", "futures"],
                },
                "symbol": {
                    "type": "string",
                    "description": "交易对，不填则返回所有挂单",
                },
            },
            "required": ["market"],
        },
    },
    {
        "name": "place_stop_order",
        "description": (
            "下止损单（止损市价或止损限价）。"
            "stop_price 是触发价格；止损限价单还需提供 price（限价）。"
            "【重要】调用前必须向用户确认并得到明确同意。"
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
                    "description": "交易对",
                },
                "side": {
                    "type": "string",
                    "enum": ["buy", "sell"],
                },
                "stop_price": {
                    "type": "number",
                    "description": "触发价格，价格达到此值时激活订单",
                },
                "order_type": {
                    "type": "string",
                    "enum": ["stop_market", "stop_limit"],
                    "description": "止损市价(stop_market)或止损限价(stop_limit)",
                },
                "amount": {
                    "type": "number",
                    "description": "下单数量，以基础货币计",
                },
                "price": {
                    "type": "number",
                    "description": "限价，仅 stop_limit 时填写",
                },
            },
            "required": ["market", "symbol", "side", "stop_price", "order_type", "amount"],
        },
    },
    {
        "name": "place_tpsl_order",
        "description": (
            "合约开仓同时设置止盈/止损价格（市价开仓 + TP/SL）。"
            "tp_price 和 sl_price 至少提供一个。"
            "【重要】调用前必须向用户确认并得到明确同意。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "合约交易对，如 BTC/USDT:USDT",
                },
                "side": {
                    "type": "string",
                    "enum": ["buy", "sell"],
                    "description": "做多(buy)或做空(sell)",
                },
                "amount": {
                    "type": "number",
                    "description": "合约张数",
                },
                "tp_price": {
                    "type": "number",
                    "description": "止盈触发价格（可选）",
                },
                "sl_price": {
                    "type": "number",
                    "description": "止损触发价格（可选）",
                },
            },
            "required": ["symbol", "side", "amount"],
        },
    },
    {
        "name": "set_leverage",
        "description": "设置合约杠杆倍数。仅合约账户可用。",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "合约交易对，如 BTC/USDT:USDT",
                },
                "leverage": {
                    "type": "integer",
                    "description": "杠杆倍数，如 1、5、10、20",
                    "minimum": 1,
                    "maximum": 100,
                },
            },
            "required": ["symbol", "leverage"],
        },
    },
    {
        "name": "set_margin_mode",
        "description": "设置合约保证金模式（逐仓或全仓）。仅合约账户可用。",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "合约交易对，如 BTC/USDT:USDT",
                },
                "mode": {
                    "type": "string",
                    "enum": ["isolated", "cross"],
                    "description": "逐仓(isolated)或全仓(cross)",
                },
            },
            "required": ["symbol", "mode"],
        },
    },
    {
        "name": "get_order",
        "description": "查询单笔订单的完整状态和成交明细（含已成交数量、均价）。",
        "input_schema": {
            "type": "object",
            "properties": {
                "market": {"type": "string", "enum": ["spot", "futures"]},
                "order_id": {"type": "string", "description": "订单 ID"},
                "symbol": {"type": "string", "description": "交易对"},
            },
            "required": ["market", "order_id", "symbol"],
        },
    },
    {
        "name": "get_fills",
        "description": "查询近期成交记录，含手续费。可按交易对过滤。",
        "input_schema": {
            "type": "object",
            "properties": {
                "market": {"type": "string", "enum": ["spot", "futures"]},
                "symbol": {"type": "string", "description": "交易对，不填返回所有"},
                "limit": {"type": "integer", "description": "返回条数，默认20", "default": 20},
            },
            "required": ["market"],
        },
    },
    {
        "name": "get_trade_history",
        "description": "查询历史成交记录，支持时间范围过滤。用于统计盈亏、手续费等。",
        "input_schema": {
            "type": "object",
            "properties": {
                "market": {"type": "string", "enum": ["spot", "futures"]},
                "symbol": {"type": "string", "description": "交易对，不填返回所有"},
                "limit": {"type": "integer", "description": "返回条数，默认50", "default": 50},
            },
            "required": ["market"],
        },
    },
    {
        "name": "get_realized_pnl",
        "description": "查询合约账户的已实现盈亏。仅合约账户可用。",
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "description": "合约交易对，不填返回所有"},
            },
            "required": [],
        },
    },
    {
        "name": "get_account_overview",
        "description": "查询账户总览：净值、可用资金、冻结资金、合约未实现盈亏、持仓数量。",
        "input_schema": {
            "type": "object",
            "properties": {
                "market": {"type": "string", "enum": ["spot", "futures"]},
            },
            "required": ["market"],
        },
    },
    {
        "name": "start_autonomous",
        "description": "启动自主模式：Agent 开始按规则自动监控市场并执行操作。",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "stop_autonomous",
        "description": "停止自主模式：清除所有调度，Agent 回到被动响应状态。",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "pause_autonomous",
        "description": "暂停自主模式：规则保留，但不再触发执行，直到 resume。",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_autonomous_status",
        "description": "查询自主模式状态：运行状态、规则列表、触发次数。",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "add_autonomous_rule",
        "description": (
            "添加一条自主执行规则。trigger 支持: "
            "time（定时，需 interval_seconds 或 cron）、"
            "price（价格触发，需 symbol/direction/price）。"
            "action 是触发时调用的工具名，params 是工具参数。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "规则名称"},
                "trigger": {"type": "string", "enum": ["time", "price"], "description": "触发类型"},
                "interval_seconds": {"type": "integer", "description": "定时触发间隔（秒），trigger=time 时用"},
                "cron": {"type": "string", "description": "Cron 表达式，如 '0 8 * * *'（每天8点），trigger=time 时用"},
                "symbol": {"type": "string", "description": "价格触发的交易对，trigger=price 时用"},
                "direction": {"type": "string", "enum": ["above", "below"], "description": "价格方向，trigger=price 时用"},
                "price": {"type": "number", "description": "触发价格，trigger=price 时用"},
                "action": {"type": "string", "description": "触发时调用的工具名"},
                "params": {"type": "object", "description": "工具参数"},
            },
            "required": ["name", "trigger", "action", "params"],
        },
    },
    {
        "name": "remove_autonomous_rule",
        "description": "删除一条自主规则（按 ID）。",
        "input_schema": {
            "type": "object",
            "properties": {
                "rule_id": {"type": "integer", "description": "规则 ID"},
            },
            "required": ["rule_id"],
        },
    },
    {
        "name": "get_trade_summary",
        "description": "统计最近 N 天的本地交易记录：笔数、买卖比例、涉及交易对。",
        "input_schema": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "description": "统计天数，默认7", "default": 7},
            },
            "required": [],
        },
    },
    {
        "name": "get_recent_conversation",
        "description": "回顾最近的对话历史（本地持久化记录）。",
        "input_schema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "返回条数，默认20", "default": 20},
            },
            "required": [],
        },
    },
    {
        "name": "get_memory",
        "description": "查看 Agent 的持久化记忆（用户偏好、常用交易对等）。",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "set_memory",
        "description": "在 Agent 记忆中保存一个键值对，跨会话持久化。",
        "input_schema": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "记忆键名"},
                "value": {"description": "记忆内容（字符串、数字或列表）"},
            },
            "required": ["key", "value"],
        },
    },
    {
        "name": "get_risk_status",
        "description": "查询当前风控状态：熔断器是否触发、当日亏损、连续亏损次数、各项限额。",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "resume_trading",
        "description": "手动重置熔断器，恢复交易。熔断后必须显式调用此工具才能继续下单。",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "record_trade_result",
        "description": "记录一笔已完成交易的盈亏，用于更新熔断器的累计亏损和连续亏损计数。"
                       "每次成交后，如果知道盈亏金额（USDT），应调用此工具。亏损传负数，盈利传正数。",
        "input_schema": {
            "type": "object",
            "properties": {
                "pnl": {
                    "type": "number",
                    "description": "已实现盈亏（USDT）。亏损为负数，如 -50.0；盈利为正数，如 30.5。",
                },
            },
            "required": ["pnl"],
        },
    },
    {
        "name": "emergency_close_all",
        "description": (
            "紧急一键清仓：撤销所有挂单，平掉所有合约持仓。"
            "【极其危险】调用前必须向用户确认并得到明确同意。"
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "send_notification",
        "description": "通过 Telegram 或飞书发送一条推送通知给用户。",
        "input_schema": {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "通知内容"},
                "level": {
                    "type": "string",
                    "enum": ["INFO", "WARNING", "CRITICAL"],
                    "description": "通知级别，默认 INFO",
                },
            },
            "required": ["message"],
        },
    },
    {
        "name": "get_notification_status",
        "description": "查询通知推送的配置状态（是否已配置 Telegram/飞书）。",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "set_price_alert",
        "description": (
            "订阅实时价格提醒。价格达到阈值时，终端会立即显示提醒。"
            "direction='above' 表示价格涨到 price 时通知；direction='below' 表示跌到 price 时通知。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "交易对，现货如 BTC/USDT，合约如 BTC/USDT:USDT",
                },
                "price": {
                    "type": "number",
                    "description": "触发价格",
                },
                "direction": {
                    "type": "string",
                    "enum": ["above", "below"],
                    "description": "above=涨到此价时提醒，below=跌到此价时提醒",
                },
            },
            "required": ["symbol", "price", "direction"],
        },
    },
    {
        "name": "list_price_alerts",
        "description": "列出所有当前价格提醒及其状态（等待中/已触发）。",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "cancel_price_alert",
        "description": "取消一个价格提醒（按 ID）。",
        "input_schema": {
            "type": "object",
            "properties": {
                "alert_id": {
                    "type": "integer",
                    "description": "提醒 ID，由 set_price_alert 返回",
                },
            },
            "required": ["alert_id"],
        },
    },
]


# ── Tool Handlers ─────────────────────────────────────────────────────────────
# Each handler receives (clients: dict, tool_input: dict) and returns a string.
# clients = {"spot": ExchangeClient, "futures": ExchangeClient, ...}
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


def handle_list_open_orders(clients: dict, tool_input: dict) -> str:
    market = tool_input["market"]
    symbol = tool_input.get("symbol")
    try:
        orders = clients[market].list_open_orders(symbol)
        if not orders:
            return "当前无挂单"
        lines = [
            f"{o['symbol']} {o['side']} {o.get('type', '')} "
            f"数量:{o['amount']} 价格:{o.get('price', '市价')} 订单号:{o['order_id']}"
            for o in orders
        ]
        return f"当前挂单（{len(orders)} 笔）:\n" + "\n".join(lines)
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败，请重试（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_place_stop_order(clients: dict, tool_input: dict) -> str:
    market = tool_input["market"]
    symbol = tool_input["symbol"]
    side = tool_input["side"]
    stop_price = tool_input["stop_price"]
    order_type = tool_input["order_type"]
    amount = tool_input["amount"]
    price = tool_input.get("price")
    try:
        result = clients[market].place_stop_order(symbol, side, stop_price, order_type, amount, price)
        price_str = f"限价 {result['price']}" if result.get("price") else "市价"
        return (
            f"止损单已下\n"
            f"  订单号: {result['order_id']}\n"
            f"  {symbol} {side} {order_type} 数量:{result['amount']}\n"
            f"  触发价: {stop_price}  {price_str}\n"
            f"  状态: {result['status']}"
        )
    except ccxt.InsufficientFunds:
        return "错误：账户余额不足"
    except ValueError as e:
        return f"错误：参数有误 — {e}"
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败，请重试（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_place_tpsl_order(clients: dict, tool_input: dict) -> str:
    symbol = tool_input["symbol"]
    side = tool_input["side"]
    amount = tool_input["amount"]
    tp_price = tool_input.get("tp_price")
    sl_price = tool_input.get("sl_price")
    try:
        result = clients["futures"].place_tpsl_order(symbol, side, amount, tp_price, sl_price)
        tp_str = f"止盈:{tp_price}" if tp_price else ""
        sl_str = f"止损:{sl_price}" if sl_price else ""
        details = "  ".join(filter(None, [tp_str, sl_str]))
        return (
            f"开仓+TP/SL 已设置\n"
            f"  订单号: {result['order_id']}\n"
            f"  {symbol} {side} 数量:{result['amount']}\n"
            f"  {details}\n"
            f"  状态: {result['status']}"
        )
    except NotImplementedError as e:
        return f"错误：{e}"
    except ValueError as e:
        return f"错误：参数有误 — {e}"
    except ccxt.InsufficientFunds:
        return "错误：账户余额不足"
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败，请重试（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_set_leverage(clients: dict, tool_input: dict) -> str:
    symbol = tool_input["symbol"]
    leverage = tool_input["leverage"]
    try:
        result = clients["futures"].set_leverage(symbol, leverage)
        return f"杠杆已设置：{result['symbol']} {result['leverage']}x"
    except NotImplementedError as e:
        return f"错误：{e}"
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败，请重试（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_set_margin_mode(clients: dict, tool_input: dict) -> str:
    symbol = tool_input["symbol"]
    mode = tool_input["mode"]
    mode_cn = "逐仓" if mode == "isolated" else "全仓"
    try:
        result = clients["futures"].set_margin_mode(symbol, mode)
        return f"保证金模式已设置：{result['symbol']} {mode_cn}（{result['mode']}）"
    except NotImplementedError as e:
        return f"错误：{e}"
    except ValueError as e:
        return f"错误：参数有误 — {e}"
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败，请重试（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_get_order(clients: dict, tool_input: dict) -> str:
    market = tool_input["market"]
    order_id = tool_input["order_id"]
    symbol = tool_input["symbol"]
    try:
        o = clients[market].get_order(order_id, symbol)
        avg = f"均价:{o['average']}" if o.get("average") else ""
        return (
            f"订单 {order_id}\n"
            f"  {o['symbol']} {o['side']} 数量:{o['amount']} 已成交:{o['filled']}\n"
            f"  价格:{o.get('price', '市价')} {avg}\n"
            f"  状态: {o['status']}"
        )
    except ccxt.OrderNotFound:
        return f"错误：订单 {order_id} 不存在"
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_get_fills(clients: dict, tool_input: dict) -> str:
    market = tool_input["market"]
    symbol = tool_input.get("symbol")
    limit = tool_input.get("limit", 20)
    try:
        fills = clients[market].get_fills(symbol, limit)
        if not fills:
            return "暂无成交记录"
        total_fee = sum(f["fee"] or 0 for f in fills)
        lines = [
            f"{f['timestamp'][:10]} {f['symbol']} {f['side']} "
            f"{f['amount']}@{f['price']} 手续费:{f['fee']} {f['fee_currency']}"
            for f in fills
        ]
        return f"近期成交（{len(fills)} 笔，总手续费约 {total_fee:.4f}）:\n" + "\n".join(lines)
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_get_trade_history(clients: dict, tool_input: dict) -> str:
    market = tool_input["market"]
    symbol = tool_input.get("symbol")
    limit = tool_input.get("limit", 50)
    try:
        trades = clients[market].get_trade_history(symbol, limit=limit)
        if not trades:
            return "暂无历史成交"
        buy_count = sum(1 for t in trades if t["side"] == "buy")
        sell_count = len(trades) - buy_count
        total_fee = sum(t["fee"] or 0 for t in trades)
        lines = [
            f"{t['timestamp'][:10]} {t['symbol']} {t['side']} "
            f"{t['amount']}@{t['price']} 费:{t['fee']}"
            for t in trades[:10]
        ]
        summary = f"历史成交（共 {len(trades)} 笔，买 {buy_count} 卖 {sell_count}，总手续费 {total_fee:.4f}）"
        return summary + "\n最近10笔:\n" + "\n".join(lines)
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_get_realized_pnl(clients: dict, tool_input: dict) -> str:
    symbol = tool_input.get("symbol")
    try:
        result = clients["futures"].get_realized_pnl(symbol)
        pnl = result["realized_pnl"]
        currency = result["currency"]
        sign = "+" if pnl >= 0 else ""
        return f"已实现盈亏：{sign}{pnl} {currency}"
    except NotImplementedError as e:
        return f"错误：{e}"
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_get_account_overview(clients: dict, tool_input: dict) -> str:
    market = tool_input["market"]
    try:
        ov = clients[market].get_account_overview()
        if market == "spot":
            return (
                f"现货账户总览\n"
                f"  USDT 总额: {ov['usdt_total']}\n"
                f"  可用: {ov['usdt_free']}  冻结: {ov['usdt_used']}\n"
                f"  持有资产种类: {ov['asset_count']}"
            )
        else:
            sign = "+" if ov["unrealized_pnl"] >= 0 else ""
            return (
                f"合约账户总览\n"
                f"  USDT 总额: {ov['usdt_total']}\n"
                f"  可用: {ov['usdt_free']}  占用: {ov['usdt_used']}\n"
                f"  未实现盈亏: {sign}{ov['unrealized_pnl']}\n"
                f"  开仓数量: {ov['open_positions']}"
            )
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_start_autonomous(clients: dict, tool_input: dict) -> str:
    auto = clients.get("autonomous")
    if auto is None:
        return "错误：AutonomousAgent 未初始化"
    auto.start()
    return "自主模式已启动，开始监控规则"


def handle_stop_autonomous(clients: dict, tool_input: dict) -> str:
    auto = clients.get("autonomous")
    if auto is None:
        return "错误：AutonomousAgent 未初始化"
    auto.stop()
    return "自主模式已停止"


def handle_pause_autonomous(clients: dict, tool_input: dict) -> str:
    auto = clients.get("autonomous")
    if auto is None:
        return "错误：AutonomousAgent 未初始化"
    auto.pause()
    return "自主模式已暂停，规则保留但不再触发"


def handle_get_autonomous_status(clients: dict, tool_input: dict) -> str:
    auto = clients.get("autonomous")
    if auto is None:
        return "错误：AutonomousAgent 未初始化"
    s = auto.get_status()
    state_cn = {
        "idle": "空闲", "monitoring": "监控中", "executing": "执行中",
        "paused": "已暂停", "circuit_broken": "熔断"
    }.get(s["state"], s["state"])
    lines = [f"状态: {state_cn}  规则数: {s['rule_count']}"]
    for r in s["rules"]:
        status = "✅" if r["enabled"] else "⏸"
        lines.append(f"  {status} [{r['id']}] {r['name']} | {r['trigger']} | 触发{r['fire_count']}次")
    return "\n".join(lines)


def handle_add_autonomous_rule(clients: dict, tool_input: dict) -> str:
    auto = clients.get("autonomous")
    if auto is None:
        return "错误：AutonomousAgent 未初始化"
    try:
        rule_id = auto.add_rule(tool_input)
        return f"规则已添加 [ID:{rule_id}]：{tool_input.get('name')}，触发类型：{tool_input.get('trigger')}"
    except Exception as e:
        return f"错误：{e}"


def handle_remove_autonomous_rule(clients: dict, tool_input: dict) -> str:
    auto = clients.get("autonomous")
    if auto is None:
        return "错误：AutonomousAgent 未初始化"
    rule_id = tool_input["rule_id"]
    removed = auto.remove_rule(rule_id)
    return f"规则 [{rule_id}] 已删除" if removed else f"错误：未找到规则 [{rule_id}]"


def handle_get_trade_summary(clients: dict, tool_input: dict) -> str:
    store = clients.get("store")
    if store is None:
        return "错误：持久化存储未初始化"
    days = tool_input.get("days", 7)
    s = store.get_trade_summary(days)
    if s["total"] == 0:
        return f"最近 {days} 天无本地交易记录"
    return (
        f"最近 {days} 天交易统计:\n"
        f"  总计 {s['total']} 笔（买 {s['buys']} 卖 {s['sells']}）\n"
        f"  涉及交易对: {', '.join(s['symbols']) or '无'}"
    )


def handle_get_recent_conversation(clients: dict, tool_input: dict) -> str:
    store = clients.get("store")
    if store is None:
        return "错误：持久化存储未初始化"
    limit = tool_input.get("limit", 20)
    msgs = store.get_recent_messages(days=1, limit=limit)
    if not msgs:
        return "无历史对话记录"
    lines = [f"[{m['timestamp'][:16]}] {m['role']}: {m['content'][:80]}" for m in msgs]
    return "\n".join(lines)


def handle_get_memory(clients: dict, tool_input: dict) -> str:
    store = clients.get("store")
    if store is None:
        return "错误：持久化存储未初始化"
    mem = store.get_memory()
    if not mem:
        return "记忆为空"
    lines = [f"  {k}: {v}" for k, v in mem.items()]
    return "Agent 记忆:\n" + "\n".join(lines)


def handle_set_memory(clients: dict, tool_input: dict) -> str:
    store = clients.get("store")
    if store is None:
        return "错误：持久化存储未初始化"
    key = tool_input["key"]
    value = tool_input["value"]
    store.set_memory(key, value)
    return f"已记住: {key} = {value}"


def handle_get_risk_status(clients: dict, tool_input: dict) -> str:
    risk = clients.get("risk")
    if risk is None:
        return "错误：RiskManager 未初始化"
    s = risk.get_status()
    cb = "🔴 已触发" if s["circuit_broken"] else "🟢 正常"
    lines = [
        f"熔断器: {cb}",
        f"当日亏损: {s['session_loss_usdt']} USDT / 上限 {s['max_session_loss_usdt']} USDT",
        f"连续亏损: {s['consecutive_losses']} 次 / 上限 {s['max_consecutive_losses']} 次",
        f"单仓上限: {s['max_position_pct']}% 总资金",
        f"品种白名单: {s['symbol_whitelist'] or '不限'}",
    ]
    if s["circuit_broken"]:
        lines.append(f"熔断原因: {s['circuit_reason']}")
    return "\n".join(lines)


def handle_resume_trading(clients: dict, tool_input: dict) -> str:
    risk = clients.get("risk")
    if risk is None:
        return "错误：RiskManager 未初始化"
    risk.resume()
    return "熔断器已重置，交易已恢复"


def handle_record_trade_result(clients: dict, tool_input: dict) -> str:
    risk = clients.get("risk")
    if risk is None:
        return "错误：RiskManager 未初始化"
    pnl = float(tool_input["pnl"])
    risk.record_trade_result(pnl)
    status = risk.get_status()
    cb = "【熔断器已触发】" if status["circuit_broken"] else ""
    return (
        f"已记录盈亏 {pnl:+.2f} USDT。"
        f"当日累计亏损: {status['session_loss_usdt']:.2f} USDT，"
        f"连续亏损次数: {status['consecutive_losses']}。{cb}"
    )


def handle_emergency_close_all(clients: dict, tool_input: dict) -> str:
    risk = clients.get("risk")
    if risk is None:
        return "错误：RiskManager 未初始化"
    actions = risk.emergency_close_all(clients)
    if not actions:
        return "无需操作（无挂单、无持仓）"
    return "紧急清仓完成:\n" + "\n".join(f"  {a}" for a in actions)


def handle_send_notification(clients: dict, tool_input: dict) -> str:
    notifier = clients.get("notifier")
    if notifier is None:
        return "错误：Notifier 未初始化"
    message = tool_input["message"]
    level = tool_input.get("level", "INFO")
    result = notifier.send(message, level)
    if result["sent"] > 0:
        return f"通知已发送（{result['sent']} 个后端）"
    reason = result.get("reason", "")
    errors = result.get("errors", [])
    if reason == "no backends configured":
        return "未配置通知后端，请在 .env 中设置 TELEGRAM_BOT_TOKEN 或 FEISHU_WEBHOOK_URL"
    if reason == "rate limited":
        return "发送过于频繁，已触发限流（每分钟最多10条）"
    return f"发送失败: {'; '.join(errors)}" if errors else "发送失败"


def handle_get_notification_status(clients: dict, tool_input: dict) -> str:
    notifier = clients.get("notifier")
    if notifier is None:
        return "错误：Notifier 未初始化"
    return notifier.status()


def handle_set_price_alert(clients: dict, tool_input: dict) -> str:
    stream = clients.get("stream")
    if stream is None:
        return "错误：实时数据流未启动"
    symbol = tool_input["symbol"]
    price = tool_input["price"]
    direction = tool_input["direction"]
    direction_cn = "上涨至" if direction == "above" else "下跌至"
    try:
        alert_id = stream.add_price_alert(symbol, price, direction)
        return (
            f"价格提醒已设置 [ID:{alert_id}]\n"
            f"  {symbol} {direction_cn} {price:.2f} 时通知\n"
            f"  实时监控已启动，触发时终端会立即显示提醒"
        )
    except ValueError as e:
        return f"错误：参数有误 — {e}"
    except Exception as e:
        return f"错误：{e}"


def handle_list_price_alerts(clients: dict, tool_input: dict) -> str:
    stream = clients.get("stream")
    if stream is None:
        return "错误：实时数据流未启动"
    alerts = stream.list_alerts()
    if not alerts:
        return "当前无价格提醒"
    return "当前价格提醒:\n" + "\n".join(f"  {a.describe()}" for a in alerts)


def handle_cancel_price_alert(clients: dict, tool_input: dict) -> str:
    stream = clients.get("stream")
    if stream is None:
        return "错误：实时数据流未启动"
    alert_id = tool_input["alert_id"]
    removed = stream.remove_alert(alert_id)
    if removed:
        return f"价格提醒 [{alert_id}] 已取消"
    return f"错误：未找到 ID 为 {alert_id} 的提醒"


# ── Handler Dispatch Map ──────────────────────────────────────────────────────

TOOL_HANDLERS = {
    "get_balance": handle_get_balance,
    "get_ticker": handle_get_ticker,
    "get_positions": handle_get_positions,
    "place_order": handle_place_order,
    "cancel_order": handle_cancel_order,
    "list_open_orders": handle_list_open_orders,
    "place_stop_order": handle_place_stop_order,
    "place_tpsl_order": handle_place_tpsl_order,
    "set_leverage": handle_set_leverage,
    "set_margin_mode": handle_set_margin_mode,
    "get_order": handle_get_order,
    "get_fills": handle_get_fills,
    "get_trade_history": handle_get_trade_history,
    "get_realized_pnl": handle_get_realized_pnl,
    "get_account_overview": handle_get_account_overview,
    "start_autonomous": handle_start_autonomous,
    "stop_autonomous": handle_stop_autonomous,
    "pause_autonomous": handle_pause_autonomous,
    "get_autonomous_status": handle_get_autonomous_status,
    "add_autonomous_rule": handle_add_autonomous_rule,
    "remove_autonomous_rule": handle_remove_autonomous_rule,
    "get_trade_summary": handle_get_trade_summary,
    "get_recent_conversation": handle_get_recent_conversation,
    "get_memory": handle_get_memory,
    "set_memory": handle_set_memory,
    "get_risk_status": handle_get_risk_status,
    "resume_trading": handle_resume_trading,
    "record_trade_result": handle_record_trade_result,
    "emergency_close_all": handle_emergency_close_all,
    "send_notification": handle_send_notification,
    "get_notification_status": handle_get_notification_status,
    "set_price_alert": handle_set_price_alert,
    "list_price_alerts": handle_list_price_alerts,
    "cancel_price_alert": handle_cancel_price_alert,
}


def execute_tool(tool_name: str, tool_input: dict, clients: dict) -> str:
    """Dispatch a tool call to the appropriate handler.

    Returns a string result to feed back to Claude as tool_result content.
    """
    handler = TOOL_HANDLERS.get(tool_name)
    if handler is None:
        return f"错误：未知工具 {tool_name!r}"
    return handler(clients, tool_input)
