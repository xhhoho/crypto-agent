# Design: KuCoin Trading Agent — Full Roadmap

**Date:** 2026-03-22
**Status:** LIVING DOCUMENT
**Topic:** Crypto Trading Agent — Complete System Roadmap (v1 → v10)

---

## Product Vision

A personal AI trading assistant that you can converse with in natural language. It connects to KuCoin, executes trades on your behalf, monitors your positions, and can be called by other AI agents as a specialized trading tool.

**Core experience:**
> 用户："帮我查一下 BTC 现价，顺便看看我的仓位"
> Agent："BTC 现在 84,230 USDT，你当前有 0.05 BTC 多单，浮盈 +$120"

**Two operating modes:**
1. **Conversational mode** — you talk to it, it helps you trade
2. **Autonomous mode** — it monitors markets and acts independently within your risk limits
3. **Tool mode (MCP)** — other agents call it as a specialized trading sub-agent

---

## Architecture

```
┌─────────────────────────────────────────────────────┐
│              Voice Interface (v11)                  │
│                 STT  ·  TTS                         │
├─────────────────────────────────────────────────────┤
│              MCP Server (v10)                       │
│      callable by other agents / Claude              │
├─────────────────────────────────────────────────────┤
│           Autonomous Loop (v9)                      │
│  scheduler · state machine · event triggers         │
├──────────────────────┬──────────────────────────────┤
│  Risk Management(v7) │  Persistence + Memory (v8)   │
│  circuit breakers    │  JSONL logs · YAML state     │
├──────────────────────┴──────────────────────────────┤
│              Notifications (v6)                     │
│           Telegram · Feishu · proactive alerts      │
├─────────────────────────────────────────────────────┤
│          Order & Position Lifecycle (v5)            │
│       fills · PnL tracking · order history          │
├─────────────────────────────────────────────────────┤
│           Real-time Data / WebSocket (v4)           │
│    price feed · order book · account events         │
├─────────────────────────────────────────────────────┤
│         Complete Execution Layer (v3)               │
│  stop · OCO · TP/SL · timeInForce · leverage        │
├─────────────────────────────────────────────────────┤
│             LLM Agent Core (v2)                     │
│   Claude API · KuCoin tools · text conversation     │
├─────────────────────────────────────────────────────┤
│              Foundation (v1) ✅                     │
│  auth · balance · ticker · market/limit · cancel    │
└─────────────────────────────────────────────────────┘
```

---

## Milestone Overview

| Version | Name | Focus | 交付后能做什么 |
|---------|------|-------|--------------|
| v1 ✅ | Foundation | KuCoin REST 工具层 | 代码调用下单 |
| v2 | LLM Agent Core | Claude + 工具调用 + 对话 | 文字对话操作交易 |
| v3 | Complete Execution | 补全所有下单类型 | 止损/OCO/杠杆等指令 |
| v4 | Real-time Data | WebSocket 实时数据 | Agent 主动播报行情变化 |
| v5 | Order Lifecycle | 订单追踪 + PnL | Agent 能报告盈亏 |
| v6 | Notifications | Telegram/Feishu 推送 | 挂单成交时主动通知 |
| v7 | Risk Management | 风控熔断 | Agent 有护栏，可放心自主运行 |
| v8 | Persistence + Memory | JSONL/YAML 文件持久化 | 记住历史、跨会话连续 |
| v9 | Autonomous Loop | 定时/事件驱动自主运行 | Agent 独立监控市场、自动执行 |
| v10 | MCP Server | 暴露为 MCP 工具服务 | 被其他 Agent 调用 |
| v11 | Voice Interface | STT + TTS 语音层 | 语音对话操作交易 |

---

## v1 — Foundation ✅

**Goal:** 干净的 KuCoin REST 工具层，作为 LLM Agent 的工具集底座。

**Delivers:**
- `KuCoinClient(market="spot"|"futures", config)` wrapping ccxt
- `get_balance()` — non-zero assets only
- `get_ticker(symbol)` — bid / ask / last / volume
- `get_positions()` — futures only
- `place_order(symbol, side, order_type, amount, price)` — market + limit
- `cancel_order(order_id, symbol)`
- Credentials in `.env`, never in logs or repr
- Sandbox smoke-test via `main.py`

**Spec:** `specs/2026-03-22-kucoin-trading-agent-design.md`
**Plan:** `plans/2026-03-22-kucoin-trading-agent-v1.md`

---

## v2 — LLM Agent Core

**Goal:** 用 Claude API 把 v1 的工具包装成可对话的 AI 助手。用文字就能操作交易。

**Delivers:**
- `agent.py` — 主入口，基于 Claude API tool use
- KuCoin 工具定义（tool schemas）：
  - `get_balance` / `get_ticker` / `get_positions`
  - `place_order` / `cancel_order`
- 对话循环：用户输入 → LLM 理解 → tool call → 结果 → 自然语言回复
- 系统提示（system prompt）：角色定义、安全边界、回复风格
- 确认机制：下单等破坏性操作 LLM 必须先向用户确认
- CLI 交互界面（终端对话）
- 支持中英文输入

**Key design decisions:**
- 使用 Claude API（`claude-opus-4-5` 或更新模型）的原生 tool use
- 工具定义与 `KuCoinClient` 方法一一对应，LLM 不直接访问 ccxt
- 系统提示明确：未经确认不得自动下单
- 对话历史保留在内存中（单次会话），跨会话持久化在 v8 解决

**对话示例:**
```
你: 帮我看看现在 BTC 的价格
Agent: BTC/USDT 当前价格 84,230 USDT，买一 84,228 / 卖一 84,232，24h 成交量 1.2B USDT

你: 帮我挂个限价买单，84000，买 0.001 BTC
Agent: 确认一下：以 84,000 USDT 限价买入 0.001 BTC（约 84 USDT），确认下单吗？
你: 确认
Agent: 已下单，订单号 vs93abc，当前状态 open
```

**Out of scope:** 止损/OCO 等高级订单（v3），WebSocket（v4），风控（v7）。

**Spec:** `specs/YYYY-MM-DD-kucoin-trading-agent-v2.md` ← 待写
**Plan:** `plans/YYYY-MM-DD-kucoin-trading-agent-v2.md` ← 待写

---

## v3 — Complete Execution Layer

**Goal:** 把所有 KuCoin 支持的下单类型都封装为 Agent 可调用的工具。

**New tools added to Agent:**
- 止损单：`place_stop_order(symbol, side, stop_price, order_type, amount, price?)`
- OCO 单：`place_oco_order(symbol, side, amount, limit_price, stop_price)` — Spot
- Futures TP/SL：`place_tpsl_order(symbol, side, amount, tp_price?, sl_price?)`
- 订单参数扩展：`time_in_force` / `post_only` / `reduce_only` / `iceberg_size`
- Futures 设置：`set_leverage(symbol, leverage)` / `set_margin_mode(symbol, mode)`
- 查询：`list_open_orders(symbol?)` / `list_order_history(symbol, limit)`

**Out of scope:** WebSocket 实时数据，风控层。

**Spec:** `specs/YYYY-MM-DD-kucoin-trading-agent-v3.md` ← 待写
**Plan:** `plans/YYYY-MM-DD-kucoin-trading-agent-v3.md` ← 待写

---

## v4 — Real-time Data (WebSocket)

**Goal:** Agent 能订阅实时数据，主动播报行情变化，不再依赖轮询。

**Delivers:**
- `KuCoinStream` 类管理 WebSocket 生命周期
- 公共频道：实时价格、Level2 订单簿（5档）、成交流
- 私有频道：订单状态更新（filled/canceled）、账户余额变动、持仓变化
- Agent 可订阅价格提醒："BTC 跌破 80,000 时通知我"
- 断线自动重连（指数退避）

**对话示例:**
```
你: BTC 跌到 80000 告诉我
Agent: 好的，已设置价格提醒，BTC/USDT 跌破 80,000 时我会通知你

[10分钟后]
Agent: ⚠️ 提醒：BTC/USDT 当前 79,980，已跌破你设置的 80,000 阈值
```

**Spec:** `specs/YYYY-MM-DD-kucoin-trading-agent-v4.md` ← 待写
**Plan:** `plans/YYYY-MM-DD-kucoin-trading-agent-v4.md` ← 待写

---

## v5 — Order & Position Lifecycle

**Goal:** Agent 对每笔订单和持仓有完整的生命周期感知，能准确报告盈亏。

**New tools:**
- `get_order(order_id, symbol)` — 单笔订单完整状态 + 成交明细
- `get_fills(symbol, limit)` — 近期成交记录含手续费
- `get_trade_history(symbol, start, end)` — 历史成交
- `get_realized_pnl(symbol)` — Futures 已实现盈亏
- `get_account_overview()` — 净值、保证金使用率、浮盈汇总

**对话示例:**
```
你: 我今天交易盈亏怎么样？
Agent: 今日已实现盈亏 +$234，手续费支出 $12，净盈亏 +$222。
       共成交 3 笔，胜率 67%（2胜1负）
```

**Spec:** `specs/YYYY-MM-DD-kucoin-trading-agent-v5.md` ← 待写
**Plan:** `plans/YYYY-MM-DD-kucoin-trading-agent-v5.md` ← 待写

---

## v6 — Notifications

**Goal:** 重要交易事件主动推送，不需要盯着屏幕。

**Delivers:**
- `Notifier` 类，支持 Telegram Bot 和飞书 Webhook 两个后端
- 通知类型：订单成交、止损触发、仓位开/平、API 报错、每日盈亏摘要
- 可配置通知级别：INFO / WARNING / CRITICAL
- 限流：每分钟最多 N 条，防刷屏
- Agent 对话中可配置："成交时发 Telegram 给我"

**Spec:** `specs/YYYY-MM-DD-kucoin-trading-agent-v6.md` ← 待写
**Plan:** `plans/YYYY-MM-DD-kucoin-trading-agent-v6.md` ← 待写

---

## v7 — Risk Management

**Goal:** 硬性风控护栏，每次下单前自动校验，熔断时 Agent 拒绝执行。

**Delivers:**
- `RiskManager` 包装 `KuCoinClient`，所有下单必须过风控
- 下单前校验：单仓上限（占总资金 %）、最大持仓数、品种白名单
- 会话级熔断：单日最大亏损、最大回撤、连续亏损次数
- 紧急指令：`emergency_close_all()` 一键清仓
- `risk_config.yaml` 配置所有参数，热更新无需重启
- Agent 对话中可查询和调整风控参数

**Key design decision:**
- 熔断触发后 sticky，必须显式 `risk.resume()` 才恢复
- LLM Agent 不能绕过风控，`RiskViolationError` 会被 Agent 转告用户

**Spec:** `specs/YYYY-MM-DD-kucoin-trading-agent-v7.md` ← 待写
**Plan:** `plans/YYYY-MM-DD-kucoin-trading-agent-v7.md` ← 待写

---

## v8 — Persistence + Memory

**Goal:** Agent 有记忆，数据有落盘，跨会话连续，可复盘。不引入数据库，借鉴 Claude Code 等优秀工具的文件化实现。

**设计原则：**
- 单用户本地工具，不需要 SQL 查询能力（那是 backtesting 的事）
- 文件即数据：可以 `cat` 看、可以 `git` 追踪、崩溃不会 corruption
- 零额外依赖：Python stdlib（`json` / `yaml`）够用

**Delivers:**

| 数据 | 格式 | 路径 |
|------|------|------|
| 对话历史 | JSONL（每行一条消息） | `data/conversations/YYYY-MM-DD.jsonl` |
| 成交 / 操作日志 | JSONL（append-only） | `data/trades.jsonl` |
| 账户快照 | JSONL（每次余额变化） | `data/balance_snapshots.jsonl` |
| Agent 状态 / 监控任务 | YAML | `data/agent_state.yaml` |
| 用户偏好 / Agent 记忆 | YAML | `data/memory.yaml` |

**参考实现：**
- 对话历史 → Claude Code 用 JSONL 存 transcript，完全相同的做法
- 配置/状态 → Git 用普通文件管理所有状态，Obsidian 用 Markdown，不需要数据库

**对话示例:**
```
你: 上次我们聊了什么？
Agent: 上次会话（昨天 14:32）：你询问了 BTC 价格，挂了一个 84,000 的限价买单，已成交。

你: 我这周交易表现怎么样？
Agent: 本周成交 5 笔，净盈亏 +$340，手续费 $18，胜率 60%（3胜2负）
```

**Spec:** `specs/YYYY-MM-DD-kucoin-trading-agent-v8.md` ← 待写
**Plan:** `plans/YYYY-MM-DD-kucoin-trading-agent-v8.md` ← 待写

---

## v9 — Autonomous Loop

**Goal:** Agent 不再被动等待，能独立运行、主动监控市场、按规则触发行动。建立在 v7（风控）+ v8（持久化）之上。

**Delivers:**
- `AutonomousAgent` 类，基于 APScheduler + asyncio 持续运行
- 三种触发器：
  - **时间触发**：`every 5m check_positions` / `daily 08:00 send_summary`
  - **价格触发**：BTC 跌破 80,000 → 执行预设操作（依赖 v4 WebSocket）
  - **事件触发**：订单成交后 → 自动挂止损单
- Agent 状态机（持久化到 `data/agent_state.yaml`，重启后恢复）：
  - `idle` / `monitoring` / `analyzing` / `executing` / `paused` / `circuit_broken`
- 所有自主操作必须过 v7 风控层
- 重大操作通过 v6 Notifications 推送
- 控制命令：`start` / `stop` / `pause` / `status`
- 崩溃自动重启（watchdog）
- Observability：心跳日志、工具调用统计、错误率

**对话示例:**
```
你: 帮我盯着 BTC，跌到 80000 就挂个限价买单 0.01
Agent: 好的，已设置监控任务，写入 agent_state.yaml，重启后自动恢复

[30分钟后，Agent 主动推送]
Agent: ⚡ BTC 触及 79,950，已挂出限价买单 0.01 BTC @ 80,000，订单号 abc123
```

**Spec:** `specs/YYYY-MM-DD-kucoin-trading-agent-v9.md` ← 待写
**Plan:** `plans/YYYY-MM-DD-kucoin-trading-agent-v9.md` ← 待写

---

## v10 — MCP Server

**Goal:** 把整个 Agent 暴露为标准 MCP 工具服务，其他 Agent 可以调用。

**Delivers:**
- `mcp_server.py` — 标准 MCP Server 实现
- 暴露的工具集（两个层级）：
  - **低层工具**：`get_balance` / `place_order` / `cancel_order` 等原子操作
  - **高层工具**：`analyze_and_trade(instruction)` — 传入自然语言指令，Agent 自主决策执行
- 认证：调用方需提供 API token
- 可被 Claude Desktop、其他 Claude Code Agent、任意 MCP 兼容客户端调用
- Webhook 入口：TradingView Alert → HTTP → Agent 执行

**对话示例（被外部 Agent 调用）：**
```
外部 Agent: [调用 analyze_and_trade("BTC 刚刚突破关键阻力位，考虑做多")]
Trading Agent: [分析当前仓位和风控限制后] 已在 84,500 开 0.01 BTC 多单，止损设在 83,000
```

**Spec:** `specs/YYYY-MM-DD-kucoin-trading-agent-v10.md` ← 待写
**Plan:** `plans/YYYY-MM-DD-kucoin-trading-agent-v10.md` ← 待写

---

## v11 — Voice Interface

**Goal:** 在 Agent 对话层上加一层 STT + TTS，变成可以说话的交易助手。

**Delivers:**
- STT（语音转文字）：Whisper API 或本地 Whisper
- TTS（文字转语音）：OpenAI TTS / ElevenLabs / macOS 系统 TTS
- Push-to-talk CLI 模式（按键说话，松开发送）
- 流式回复：LLM 边生成边播报，减少延迟
- 唤醒词支持（可选）

**Spec:** `specs/YYYY-MM-DD-kucoin-trading-agent-v11.md` ← 待写
**Plan:** `plans/YYYY-MM-DD-kucoin-trading-agent-v11.md` ← 待写

---

## Technology Stack

| 层 | 技术选型 |
|----|---------|
| 语言 | Python 3.11+ |
| 交易所接口 | ccxt 4.x |
| WebSocket | ccxt pro (async) |
| LLM | Claude API（Anthropic SDK） |
| MCP Server | `mcp` Python SDK |
| 配置 / 密钥 | python-dotenv |
| 持久化 | JSONL（日志/历史）+ YAML（状态/配置），Python stdlib |
| 日志 | structlog（结构化日志，输出 JSON） |
| 通知 | python-telegram-bot + httpx（飞书） |
| 语音 STT | OpenAI Whisper API |
| 语音 TTS | OpenAI TTS / ElevenLabs |
| 调度 | APScheduler |

---

## Iteration Sequence

```
v1 ✅ → v2 → v3 → v4 → v5    ← 核心 Agent + 完整工具集
v6 → v7                        ← 上实盘前的通知和风控
v8 → v9                        ← 持久化基础 → 真正自主运行
v10                             ← 开放给其他 Agent 调用
v11                             ← 语音层（最后加）
```

**原则：** 每个版本独立可运行，不跳版本。v2 完成后就有一个可用的文字交易助手。
