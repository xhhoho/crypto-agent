# Design: KuCoin Trading Agent v2

**Date:** 2026-03-22
**Status:** DRAFT
**Topic:** LLM Agent Core — Claude API + 工具调用 + 文字对话界面

---

## Problem Statement

v1 提供了干净的 KuCoin REST 工具层，但只能通过代码调用。v2 在此之上加一个 LLM Agent 大脑，让用户可以用自然语言（中文/英文）操作交易，Claude 负责理解意图、调用工具、回复结果。

## Scope (v2)

**In scope:**
- Claude API 集成（tool use 模式）
- 5 个 KuCoin 工具定义（schema + handler）
- 多轮对话循环
- 下单/撤单的二次确认机制
- 系统提示（角色、安全边界、语言风格）
- CLI 交互界面（终端）

**Out of scope（延至 v3+）:**
- 止损/OCO 等高级订单类型
- WebSocket 实时数据
- 风控层
- 持久化 / 跨会话记忆
- MCP Server
- 语音

---

## Architecture

```
用户输入（终端）
      ↓
  agent.py  ←→  对话历史（内存）
      ↓
 Claude API（tool use）
      ↓
 tools/kucoin_tools.py
  ├── get_balance()
  ├── get_ticker()
  ├── get_positions()
  ├── place_order()       ← 需要用户确认
  └── cancel_order()      ← 需要用户确认
      ↓
 KuCoinClient（v1）
      ↓
  KuCoin API
```

---

## File Structure

```
crypto-agent/
├── (v1 files: config.py, kucoin_client.py, main.py ...)
├── tools/
│   ├── __init__.py
│   └── kucoin_tools.py   # 工具 schema 定义 + handler 函数
├── system_prompt.py      # 系统提示定义
├── agent.py              # 对话循环核心逻辑
└── main_agent.py         # CLI 入口
```

---

## Key Design Decisions

### 1. 模型选择

使用 `claude-sonnet-4-6`（当前版本），通过 `CLAUDE_MODEL` 环境变量可切换。

```env
CLAUDE_MODEL=claude-sonnet-4-6
```

理由：Sonnet 在工具调用上响应快，成本合理。需要更强推理能力时可换 Opus。

### 2. 工具定义结构

工具分两部分：
- **Schema**：JSON 格式的工具描述，传给 Claude API
- **Handler**：Python 函数，接收 Claude 的 tool_use 参数，调用 `KuCoinClient`，返回结果字符串

```python
# tools/kucoin_tools.py 结构
TOOL_SCHEMAS = [...]          # 传给 Claude 的 tool 定义列表
TOOL_HANDLERS: dict[str, callable]  # name → handler 函数映射
```

### 3. 确认机制

**破坏性操作（place_order、cancel_order）必须二次确认。**

实现方式：系统提示中明确要求 Claude 在执行这两个工具之前，先用自然语言向用户确认操作细节，用户回复"确认"/"是"/"yes"后才调用工具。

不在代码层做拦截，而是依赖 system prompt 约束 LLM 行为。理由：更自然，Claude 可以用中文描述即将执行的操作，用户体验更好。

### 4. 对话历史管理

对话历史保存在内存中的列表，整个会话共享一个列表。格式遵循 Anthropic Messages API：

```python
messages: list[dict] = []
# {"role": "user", "content": "..."}
# {"role": "assistant", "content": [...]}  # 含 tool_use blocks
# {"role": "user", "content": [...]}       # 含 tool_result blocks
```

超长对话不截断（v2 不做），token 超限时报错提示用户重启会话。v8 持久化时再解决。

### 5. 工具执行错误处理

Handler 捕获所有异常，返回错误描述字符串而不是抛出异常。Claude 收到错误信息后用自然语言告知用户。

```python
def handle_get_balance(client, args):
    try:
        result = client.get_balance()
        return str(result)
    except ccxt.AuthenticationError:
        return "错误：API 认证失败，请检查 .env 中的密钥配置"
    except Exception as e:
        return f"错误：{e}"
```

### 6. 系统提示语言策略

默认用中文回复。系统提示中声明：
- 默认用中文回复
- 用户用英文提问时用英文回复
- 数字/金额/交易对符号保持原格式（不翻译 BTC/USDT）

### 7. CLI 界面

简单的 `input()` 循环。`exit` / `quit` / `q` 退出。Ctrl+C 优雅退出。

---

## Tool Schemas

### get_balance
```json
{
  "name": "get_balance",
  "description": "查询账户余额，只返回非零资产",
  "input_schema": {
    "type": "object",
    "properties": {
      "market": {
        "type": "string",
        "enum": ["spot", "futures"],
        "description": "查询现货或合约账户"
      }
    },
    "required": ["market"]
  }
}
```

### get_ticker
```json
{
  "name": "get_ticker",
  "description": "查询某交易对的实时行情，返回买一/卖一/最新价/成交量",
  "input_schema": {
    "type": "object",
    "properties": {
      "market": {"type": "string", "enum": ["spot", "futures"]},
      "symbol": {
        "type": "string",
        "description": "交易对。现货格式: BTC/USDT；合约格式: BTC/USDT:USDT"
      }
    },
    "required": ["market", "symbol"]
  }
}
```

### get_positions
```json
{
  "name": "get_positions",
  "description": "查询合约当前持仓，无持仓时返回空列表。仅合约账户可用",
  "input_schema": {
    "type": "object",
    "properties": {},
    "required": []
  }
}
```

### place_order
```json
{
  "name": "place_order",
  "description": "下单。市价单不需要 price，限价单必须提供 price。调用前必须向用户确认",
  "input_schema": {
    "type": "object",
    "properties": {
      "market": {"type": "string", "enum": ["spot", "futures"]},
      "symbol": {"type": "string"},
      "side": {"type": "string", "enum": ["buy", "sell"]},
      "order_type": {"type": "string", "enum": ["market", "limit"]},
      "amount": {"type": "number"},
      "price": {"type": "number", "description": "限价单必填；市价单不填"}
    },
    "required": ["market", "symbol", "side", "order_type", "amount"]
  }
}
```

### cancel_order
```json
{
  "name": "cancel_order",
  "description": "撤销挂单。调用前必须向用户确认",
  "input_schema": {
    "type": "object",
    "properties": {
      "market": {"type": "string", "enum": ["spot", "futures"]},
      "order_id": {"type": "string"},
      "symbol": {"type": "string"}
    },
    "required": ["market", "order_id", "symbol"]
  }
}
```

---

## System Prompt

```
你是一个专业的 KuCoin 加密货币交易助手。你可以帮助用户查询账户余额、实时行情、持仓状态，以及下单和撤单。

【语言】
- 默认用中文回复
- 用户用英文提问时用英文回复
- 数字、金额、交易对符号保持原格式

【安全规则 - 必须遵守】
- 执行 place_order 或 cancel_order 之前，必须先向用户清晰描述即将执行的操作，等待用户明确确认后才调用工具
- 确认描述需包含：交易对、方向（买/卖）、类型（市价/限价）、数量、价格（限价单）
- 用户说"确认"、"是"、"yes"、"ok"、"好"等表示同意时，才执行
- 如果用户意图不明确，先询问清楚再操作

【回复风格】
- 简洁、专业，不废话
- 数字保留合理精度（价格 2 位小数，数量 4-6 位小数）
- 遇到错误直接告知原因，并给出可能的解决建议

【当前环境】
- 沙盒模式：{sandbox_mode}
- 可用市场：现货（spot）、合约（futures）
```

---

## Error Handling

| 场景 | 处理方式 |
|------|---------|
| API 认证失败 | 告知用户检查 `.env` 密钥 |
| 余额不足 | 告知用户当前余额，建议减少数量 |
| 网络错误 | 提示重试 |
| 错误的交易对格式 | 提示正确格式（现货 BTC/USDT，合约 BTC/USDT:USDT）|
| Claude API 超时 | 提示用户重试 |
| 对话历史过长 | 提示用户输入 `reset` 开启新会话 |

---

## Success Criteria (v2)

- [ ] 用自然语言查询现货余额，返回非零资产列表
- [ ] 用自然语言查询 BTC/USDT 行情，返回买一/卖一/最新价
- [ ] 查询合约持仓，空仓时返回"暂无持仓"
- [ ] 下限价单时 Claude 先确认，用户确认后执行，返回订单号
- [ ] 下市价单时 Claude 先确认，用户确认后执行
- [ ] 撤单时 Claude 先确认，用户确认后执行
- [ ] API 报错时 Claude 用中文解释原因
- [ ] `exit` / `q` 可退出，Ctrl+C 优雅退出
- [ ] 凭证不出现在任何输出中
