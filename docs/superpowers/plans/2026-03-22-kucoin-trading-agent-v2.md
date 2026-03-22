# KuCoin Trading Agent v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 v1 的 KuCoinClient 之上，接入 Claude API，构建可自然语言对话的 AI 交易助手。

**Architecture:** `main_agent.py` → `agent.py`（对话循环）→ `tools/kucoin_tools.py`（工具 schema + handler）→ `KuCoinClient`（v1）→ KuCoin API

**Tech Stack:** Python 3.11+, anthropic SDK, ccxt 4.x, python-dotenv

**Spec:** `docs/superpowers/specs/2026-03-22-kucoin-trading-agent-v2-design.md`

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `requirements.txt` | Modify | 新增 `anthropic>=0.40.0` |
| `.env.example` | Modify | 新增 `ANTHROPIC_API_KEY`, `CLAUDE_MODEL` |
| `tools/__init__.py` | Create | 空文件，标记 package |
| `tools/kucoin_tools.py` | Create | 5 个工具的 schema 定义 + handler 函数 |
| `system_prompt.py` | Create | 系统提示字符串 |
| `agent.py` | Create | 多轮对话循环核心逻辑 |
| `main_agent.py` | Create | CLI 入口 |

---

## Task 1: 依赖与配置更新

**Files:** `requirements.txt`, `.env.example`, `.env`

- [ ] **Step 1: 更新 `requirements.txt`，新增 anthropic SDK**

```
ccxt>=4.0.0
python-dotenv>=1.0.0
anthropic>=0.40.0
```

- [ ] **Step 2: 更新 `.env.example`，新增 Claude 相关变量**

在文件末尾追加：
```env
# Claude API
ANTHROPIC_API_KEY=your_anthropic_api_key
CLAUDE_MODEL=claude-sonnet-4-6
```

- [ ] **Step 3: 在 `.env` 中填入真实的 `ANTHROPIC_API_KEY`**

```bash
# 编辑 .env，填入你的 Anthropic API Key
# 获取地址：https://console.anthropic.com/
```

- [ ] **Step 4: 安装新依赖**

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

期望输出：`Successfully installed anthropic-0.x.x ...`

- [ ] **Step 5: 验证 anthropic SDK 可导入**

```bash
python -c "import anthropic; print('anthropic version:', anthropic.__version__)"
```

期望输出：`anthropic version: 0.x.x`

- [ ] **Step 6: Commit**

```bash
git add requirements.txt .env.example
git commit -m "feat: add anthropic SDK dependency and Claude env config"
```

---

## Task 2: 工具定义（`tools/kucoin_tools.py`）

**Files:** `tools/__init__.py`, `tools/kucoin_tools.py`

- [ ] **Step 1: 创建 `tools/__init__.py`**

空文件即可：
```python
```

- [ ] **Step 2: 创建 `tools/kucoin_tools.py`**

```python
"""KuCoin tool schemas and handlers for Claude API tool use."""

import ccxt
from kucoin_client import KuCoinClient
from config import Config

# ── Tool Schemas ──────────────────────────────────────────────────────────────
# These are passed directly to the Claude API as the `tools` parameter.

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
    """Fetch account balance for spot or futures."""
    market = tool_input["market"]
    try:
        result = clients[market].get_balance()
        if not result:
            return "账户暂无资产"
        lines = [f"{asset}: 可用 {info['free']}, 冻结 {info['used']}, 总计 {info['total']}"
                 for asset, info in result.items()]
        return "\n".join(lines)
    except ccxt.AuthenticationError:
        return "错误：API 认证失败，请检查 .env 中的密钥配置"
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败，请重试（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_get_ticker(clients: dict, tool_input: dict) -> str:
    """Fetch current ticker for a symbol."""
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
    """Fetch open futures positions."""
    try:
        positions = clients["futures"].get_positions()
        if not positions:
            return "当前无持仓"
        lines = []
        for p in positions:
            lines.append(
                f"{p.get('symbol')} {p.get('side')} "
                f"数量:{p.get('contracts')} 开仓价:{p.get('entryPrice')} "
                f"浮盈:{p.get('unrealizedPnl', 'N/A')}"
            )
        return "\n".join(lines)
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败，请重试（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_place_order(clients: dict, tool_input: dict) -> str:
    """Place a buy or sell order."""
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
        return f"错误：交易对格式不正确，请检查 symbol 格式"
    except ValueError as e:
        return f"错误：参数有误 — {e}"
    except ccxt.NetworkError as e:
        return f"错误：网络连接失败，请重试（{e}）"
    except Exception as e:
        return f"错误：{e}"


def handle_cancel_order(clients: dict, tool_input: dict) -> str:
    """Cancel an open order."""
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

    Args:
        tool_name:  Name of the tool as returned by Claude API
        tool_input: Parsed JSON input from Claude API
        clients:    Dict with "spot" and "futures" KuCoinClient instances

    Returns:
        String result to feed back to Claude as tool_result content
    """
    handler = TOOL_HANDLERS.get(tool_name)
    if handler is None:
        return f"错误：未知工具 {tool_name!r}"
    return handler(clients, tool_input)
```

- [ ] **Step 3: 验证工具模块可导入**

```bash
python -c "from tools.kucoin_tools import TOOL_SCHEMAS, execute_tool; print(f'{len(TOOL_SCHEMAS)} tools defined')"
```

期望输出：`5 tools defined`

- [ ] **Step 4: Commit**

```bash
git add tools/
git commit -m "feat: define 5 KuCoin tool schemas and handlers for Claude tool use"
```

---

## Task 3: 系统提示（`system_prompt.py`）

**Files:** `system_prompt.py`

- [ ] **Step 1: 创建 `system_prompt.py`**

```python
"""System prompt for the KuCoin trading assistant."""


def build_system_prompt(sandbox: bool) -> str:
    """Build the system prompt, injecting runtime context.

    Args:
        sandbox: Whether running in sandbox mode

    Returns:
        Complete system prompt string
    """
    sandbox_label = "沙盒测试环境（非真实资金）" if sandbox else "⚠️ 真实交易环境（真实资金）"

    return f"""你是一个专业的 KuCoin 加密货币交易助手，帮助用户查询账户信息和执行交易操作。

【当前环境】
{sandbox_label}

【语言规则】
- 默认用中文回复
- 用户用英文提问时用英文回复
- 数字、金额、交易对符号保持原格式（不翻译 BTC/USDT 等）

【安全规则 — 必须严格遵守】
- 执行 place_order 或 cancel_order 之前，必须先向用户清晰描述即将执行的操作
- 确认描述必须包含：交易对、方向（买/卖）、类型（市价/限价）、数量、价格（限价单）
- 只有用户明确回复"确认"、"是"、"yes"、"ok"、"好"等肯定词后，才能调用工具
- 用户意图不明确时，先询问清楚再操作，不要猜测

【回复风格】
- 简洁专业，不废话，不加无意义的客套语
- 价格保留 2 位小数，数量保留 4-6 位有效数字
- 遇到错误直接说明原因，并给出可能的解决建议
- 工具调用结果直接呈现，不重复描述已知信息"""
```

- [ ] **Step 2: 验证模块可导入**

```bash
python -c "from system_prompt import build_system_prompt; p = build_system_prompt(True); print(p[:80])"
```

期望输出：系统提示前 80 个字符

- [ ] **Step 3: Commit**

```bash
git add system_prompt.py
git commit -m "feat: system prompt with sandbox context, safety rules, language policy"
```

---

## Task 4: 对话循环核心（`agent.py`）

**Files:** `agent.py`

- [ ] **Step 1: 创建 `agent.py`**

```python
"""Core conversation loop for the KuCoin trading agent."""

import os
import anthropic
from config import Config, load_config
from kucoin_client import KuCoinClient
from system_prompt import build_system_prompt
from tools.kucoin_tools import TOOL_SCHEMAS, execute_tool


class TradingAgent:
    """Conversational KuCoin trading assistant powered by Claude.

    Maintains conversation history in memory for the duration of the session.
    Each call to chat() appends to the history and returns the assistant's reply.
    """

    def __init__(self, config: Config) -> None:
        self._config = config
        self._client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self._model = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")
        self._system = build_system_prompt(config.sandbox)
        self._messages: list[dict] = []

        # Initialise both market clients upfront
        self._kucoin_clients = {
            "spot": KuCoinClient(market="spot", config=config),
            "futures": KuCoinClient(market="futures", config=config),
        }

    def chat(self, user_input: str) -> str:
        """Send a user message and return the assistant's reply.

        Handles multi-step tool use internally: if Claude responds with tool
        calls, they are executed and fed back until Claude returns a text reply.

        Args:
            user_input: Raw text from the user

        Returns:
            Assistant's final text response
        """
        self._messages.append({"role": "user", "content": user_input})

        while True:
            response = self._client.messages.create(
                model=self._model,
                max_tokens=4096,
                system=self._system,
                tools=TOOL_SCHEMAS,
                messages=self._messages,
            )

            # Append assistant response to history
            self._messages.append({"role": "assistant", "content": response.content})

            # If no tool calls, return the text reply
            if response.stop_reason == "end_turn":
                return self._extract_text(response.content)

            # Process tool calls
            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        result = execute_tool(
                            tool_name=block.name,
                            tool_input=block.input,
                            clients=self._kucoin_clients,
                        )
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                        })

                # Feed tool results back to Claude
                self._messages.append({"role": "user", "content": tool_results})
                continue  # Loop: Claude will now process the results

            # Unexpected stop reason
            return f"[意外停止: {response.stop_reason}]"

    def reset(self) -> None:
        """Clear conversation history to start a fresh session."""
        self._messages.clear()

    @staticmethod
    def _extract_text(content: list) -> str:
        """Extract text from a list of content blocks."""
        parts = [block.text for block in content if hasattr(block, "text")]
        return "\n".join(parts) if parts else ""
```

- [ ] **Step 2: 验证模块可导入**

```bash
python -c "from agent import TradingAgent; print('TradingAgent imported OK')"
```

期望输出：`TradingAgent imported OK`

- [ ] **Step 3: 快速单元验证（不需要 KuCoin API）**

```bash
python -c "
import os
os.environ.setdefault('ANTHROPIC_API_KEY', 'test')
from agent import TradingAgent
from config import load_config
# Just verify class instantiation structure (will fail on API call, that's fine)
print('TradingAgent class OK')
"
```

期望输出：`TradingAgent class OK`

- [ ] **Step 4: Commit**

```bash
git add agent.py
git commit -m "feat: TradingAgent conversation loop with Claude tool use and multi-turn handling"
```

---

## Task 5: CLI 入口（`main_agent.py`）

**Files:** `main_agent.py`

- [ ] **Step 1: 创建 `main_agent.py`**

```python
"""CLI entry point for the KuCoin trading agent.

Run:
    python main_agent.py

Commands:
    exit / quit / q  — exit the session
    reset            — clear conversation history
"""

from config import load_config
from agent import TradingAgent

BANNER = """
╔═══════════════════════════════════════╗
║     KuCoin Trading Agent  v2          ║
║     输入 exit 退出，reset 重置对话     ║
╚═══════════════════════════════════════╝
"""

EXIT_COMMANDS = {"exit", "quit", "q", "退出"}
RESET_COMMANDS = {"reset", "重置"}


def main() -> None:
    config = load_config()
    agent = TradingAgent(config)

    print(BANNER)
    mode = "沙盒模式" if config.sandbox else "⚠️  真实交易模式"
    print(f"当前模式: {mode}\n")

    while True:
        try:
            user_input = input("你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见！")
            break

        if not user_input:
            continue

        if user_input.lower() in EXIT_COMMANDS:
            print("再见！")
            break

        if user_input.lower() in RESET_COMMANDS:
            agent.reset()
            print("对话已重置，开始新会话\n")
            continue

        try:
            reply = agent.chat(user_input)
            print(f"\nAgent: {reply}\n")
        except Exception as e:
            print(f"\n[错误] {e}\n")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Commit**

```bash
git add main_agent.py
git commit -m "feat: CLI entry point with banner, exit/reset commands, error handling"
```

---

## Task 6: 端到端验证

**Prerequisites:** `.env` 已填入真实 `ANTHROPIC_API_KEY` + KuCoin 沙盒密钥，`KUCOIN_SANDBOX=true`

- [ ] **Step 1: 启动 Agent**

```bash
python main_agent.py
```

期望输出：Banner 显示，模式显示"沙盒模式"

- [ ] **Step 2: 验证余额查询**

```
你: 帮我看看现货账户余额
```

期望：Agent 调用 `get_balance`，返回账户中的资产（沙盒通常预充 USDT）

- [ ] **Step 3: 验证行情查询**

```
你: BTC现在多少钱
```

期望：Agent 调用 `get_ticker("spot", "BTC/USDT")`，返回买一/卖一/最新价

- [ ] **Step 4: 验证合约持仓查询**

```
你: 我现在有哪些合约持仓
```

期望：Agent 调用 `get_positions()`，返回"当前无持仓"或持仓列表

- [ ] **Step 5: 验证下单确认流程**

```
你: 帮我在现货挂个限价买单，BTC，买0.0001个，价格50000
```

期望：Agent **先描述操作并要求确认**，不直接下单

```
你: 确认
```

期望：Agent 调用 `place_order`，返回订单号

- [ ] **Step 6: 验证撤单确认流程**

```
你: 帮我撤刚才那个单
```

期望：Agent 先确认撤单操作

```
你: 确认
```

期望：Agent 调用 `cancel_order`，返回撤单成功

- [ ] **Step 7: 验证 reset 功能**

```
你: reset
```

期望：输出"对话已重置"

- [ ] **Step 8: 验证退出**

```
你: exit
```

期望：输出"再见！"，程序退出

- [ ] **Step 9: Final commit**

```bash
git add -A
git commit -m "feat: v2 complete — conversational KuCoin trading agent with Claude tool use"
git tag v2.0.0
```

---

## v2 Success Criteria Checklist

- [ ] 自然语言查询现货余额 → 返回非零资产列表
- [ ] 自然语言查询行情 → 返回 bid/ask/last
- [ ] 查询合约持仓 → 空仓返回"当前无持仓"
- [ ] 下限价单：Claude 先确认 → 用户确认 → 执行 → 返回订单号
- [ ] 下市价单：Claude 先确认 → 用户确认 → 执行
- [ ] 撤单：Claude 先确认 → 用户确认 → 执行
- [ ] API 报错时 Claude 用中文解释原因
- [ ] `exit` / `q` 正常退出
- [ ] `reset` 清空对话历史
- [ ] 凭证不出现在任何输出中
