# KuCoin Trading Agent v8 Implementation Plan — Persistence + Memory

> **For agentic workers:** Use superpowers:executing-plans to implement task-by-task.

**Goal:** Agent 有记忆，数据落盘，跨会话连续可复盘。文件化实现，零额外依赖。

**Spec:** `docs/superpowers/specs/2026-03-23-kucoin-trading-agent-v8-design.md`

**设计原则:** 单用户本地工具 → 文件化（借鉴 Claude Code）：JSONL append-only + YAML key-value。不用 SQLite。

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `persistence.py` | Create | `PersistenceStore` — JSONL 对话/交易记录 + YAML 记忆 |
| `.gitignore` | Modify | 新增 `data/` |
| `tools/kucoin_tools.py` | Modify | 新增 4 个工具 schema + handler |
| `agent.py` | Modify | 初始化 PersistenceStore，自动记录对话和交易 |

---

## Task 1: 创建 persistence.py

**Files:** `persistence.py`

目录结构：
```
data/
├── conversations/
│   └── 2026-03-23.jsonl   ← 每行一条消息，按日分文件
├── trades.jsonl            ← 所有成交记录，append-only
└── memory.yaml             ← agent 偏好和记忆，key-value
```

- [ ] **Step 1: 定义目录常量和 PersistenceStore.__init__**

```python
DATA_DIR = Path("data")
CONVERSATIONS_DIR = DATA_DIR / "conversations"
TRADES_FILE = DATA_DIR / "trades.jsonl"
MEMORY_FILE = DATA_DIR / "memory.yaml"
```

`__init__` 自动创建目录（`mkdir(parents=True, exist_ok=True)`）

- [ ] **Step 2: 实现 log_message(role, content)**

append 一行 JSON 到 `conversations/YYYY-MM-DD.jsonl`：
```json
{"timestamp": "...", "role": "user", "content": "..."}
```

- [ ] **Step 3: 实现 log_trade(trade_dict)**

append 一行 JSON 到 `trades.jsonl`，自动加 `timestamp` 字段。

- [ ] **Step 4: 实现 get_trade_summary(days=7) → str**

读取 trades.jsonl，过滤最近 N 天，统计笔数/买卖比/涉及交易对。

- [ ] **Step 5: 实现 get_recent_conversation(n=10) → list[dict]**

读取今日 jsonl，返回最近 n 条消息。

- [ ] **Step 6: 实现 get_memory(key=None) / set_memory(key, value)**

读写 `memory.yaml`（pyyaml）。`key=None` 时返回全部。

- [ ] **Step 7: 验证语法**

```bash
python -m py_compile persistence.py && echo "OK"
```

- [ ] **Step 8: Commit**

```bash
git add persistence.py
git commit -m "feat: v8 PersistenceStore — JSONL conversations/trades + YAML memory, zero extra deps"
```

---

## Task 2: .gitignore + 工具

**Files:** `.gitignore`, `tools/kucoin_tools.py`

- [ ] **Step 1: 新增 `data/` 到 .gitignore**

个人数据不上传。

- [ ] **Step 2: 新增 `get_trade_summary` schema + handler**

input_schema: `days` (int, default 7)

- [ ] **Step 3: 新增 `get_recent_conversation` schema + handler**

input_schema: `n` (int, default 10)

- [ ] **Step 4: 新增 `get_memory` schema + handler**

input_schema: `key` (optional)

- [ ] **Step 5: 新增 `set_memory` schema + handler**

input_schema: `key` (required), `value` (required)

- [ ] **Step 6: Commit**

```bash
git add .gitignore tools/kucoin_tools.py
git commit -m "feat: v8 tools — get/set_memory, get_trade_summary, get_recent_conversation"
```

---

## Task 3: 接入 agent.py

**Files:** `agent.py`

- [ ] **Step 1: 初始化 PersistenceStore 并注入 clients**

```python
self._store = PersistenceStore()
self._kucoin_clients["store"] = self._store
```

- [ ] **Step 2: chat() 中自动记录用户消息和 assistant 回复**

```python
self._store.log_message("user", user_input)
# ... Claude 回复后 ...
self._store.log_message("assistant", reply)
```

- [ ] **Step 3: _execute_with_risk() 中成功下单后自动记录交易**

```python
if tool_name in ORDER_TOOLS and not result.startswith("错误"):
    self._store.log_trade({**tool_input, "tool": tool_name, "result": result[:120]})
```

- [ ] **Step 4: Commit**

```bash
git add agent.py
git commit -m "feat: v8 complete — auto-log conversations and trades to JSONL"
```

---

## Task 4: 验证

- [ ] **Step 1: 运行 agent，发几条消息后检查文件**

```bash
ls data/conversations/
cat data/conversations/2026-03-23.jsonl | head -5
```

- [ ] **Step 2: 验证 set_memory**

```
你: 帮我记住我常用 BTC/USDT
```
期望：调用 `set_memory`，data/memory.yaml 有对应 key

---

## v8 Success Criteria

- [ ] 每条用户消息/回复自动写入 conversations JSONL
- [ ] 成功下单自动写入 trades.jsonl（含工具名和结果）
- [ ] `get_memory` / `set_memory` 跨会话持久
- [ ] `data/` 在 .gitignore，不上传
- [ ] 零新增依赖（stdlib json + pathlib，pyyaml 已有）
