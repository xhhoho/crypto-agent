# KuCoin Trading Agent v9 Implementation Plan — Autonomous Loop

> **For agentic workers:** Use superpowers:executing-plans to implement task-by-task.

**Goal:** Agent 不再被动等待，能独立运行、主动监控市场、按规则触发行动。

**Spec:** `docs/superpowers/specs/2026-03-23-kucoin-trading-agent-v9-design.md`

**关键约束:**
- 所有自主执行必须过 v7 RiskManager
- 每次执行通过 v6 Notifier 推送
- 执行记录写入 v8 PersistenceStore
- 价格触发通过 v4 KuCoinStream callback（不轮询）

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `requirements.txt` | Modify | 新增 `apscheduler>=3.10.0` |
| `autonomous.py` | Create | `AutonomousAgent` — 状态机 + APScheduler + price trigger |
| `tools/kucoin_tools.py` | Modify | 新增 6 个工具 schema + handler |
| `agent.py` | Modify | 初始化 AutonomousAgent，注入 clients |
| `main_agent.py` | Modify | Banner 更新为 v9 |

---

## Task 1: 依赖安装

**Files:** `requirements.txt`

- [ ] **Step 1: 新增 apscheduler**

```
apscheduler>=3.10.0
```

- [ ] **Step 2: 安装**

```bash
source .venv/bin/activate
pip install "apscheduler>=3.10.0"
```

- [ ] **Step 3: 验证可导入**

```bash
python -c "from apscheduler.schedulers.background import BackgroundScheduler; print('apscheduler OK')"
```

- [ ] **Step 4: Commit**

```bash
git add requirements.txt
git commit -m "feat: add apscheduler for v9 autonomous time triggers"
```

---

## Task 2: 创建 autonomous.py

**Files:** `autonomous.py`

- [ ] **Step 1: 定义常量和状态机**

```python
STATE_FILE = Path("data/agent_state.yaml")
_VALID_STATES = {"idle", "monitoring", "executing", "paused", "circuit_broken"}
```

- [ ] **Step 2: 实现 AutonomousAgent.__init__**

参数：`agent` (TradingAgent), `clients` (dict)
初始化：`_state`, `_rules`, `_lock`, `_scheduler`, `_running`, `_next_rule_id`
调用 `_load_state()`（从 yaml 恢复规则，不恢复 running 状态）

- [ ] **Step 3: 实现 start() / stop() / pause() / resume()**

`start()`: 启动 BackgroundScheduler，`_set_state("monitoring")`，调用 `_restore_rules()`，save state
`stop()`: `_running=False`，shutdown scheduler，`_set_state("idle")`，save state
`pause()` / `resume()`: 切换状态，save state

- [ ] **Step 4: 实现 add_rule(rule) → int**

自动分配 rule_id，设默认字段（enabled, created_at, fire_count），追加到 `_rules`，调用 `_register_rule(rule)`，save state

Rule schema（支持的字段）：
- `trigger`: `"time"` | `"price"` | `"event"`
- 时间触发：`interval_seconds` 或 `cron`（5段 cron 表达式）
- 价格触发：`symbol`, `direction` (above/below), `price`
- `action`: tool name, `params`: dict

- [ ] **Step 5: 实现 fire_rule(rule) → str**

状态检查（paused/circuit_broken/idle 时跳过）
`_set_state("executing")` → `self._agent._execute_with_risk(action, params)` → 更新 fire_count/last_fired → Notifier 推送 → store 记录 → `_set_state("monitoring")`

- [ ] **Step 6: 实现 _register_rule(rule)**

`trigger == "time"`:
- `interval_seconds`: APScheduler IntervalTrigger
- `cron`: APScheduler CronTrigger（解析 5 段 cron）

`trigger == "price"`:
- 定义 `price_callback`：调用 `fire_rule(rule)`，完成后**重新注册**新的 price alert（re-arm）
- 调用 `stream.add_price_alert(symbol, price, direction, callback=price_callback)`
- 保存 `rule["_stream_alert_id"]`

- [ ] **Step 7: 实现 _save_state() / _load_state()**

`_save_state()`: 写 `data/agent_state.yaml`（排除以 `_` 开头的私有字段）
`_load_state()`: 读 yaml，恢复 `_rules` 和 `_next_rule_id`

- [ ] **Step 8: 验证语法**

```bash
python -m py_compile autonomous.py && echo "OK"
```

- [ ] **Step 9: Commit**

```bash
git add autonomous.py
git commit -m "feat: v9 AutonomousAgent — state machine, APScheduler time triggers, price triggers with re-arm"
```

---

## Task 3: 工具定义（6 个新工具）

**Files:** `tools/kucoin_tools.py`

- [ ] **Step 1: 新增 `start_autonomous` / `stop_autonomous` / `pause_autonomous` schemas**

均无 required 参数。

- [ ] **Step 2: 新增 `get_autonomous_status` schema**

返回状态、规则列表、每条规则的 fire_count

- [ ] **Step 3: 新增 `add_autonomous_rule` schema**

input_schema（所有字段 optional 除 trigger 和 action）：
`name`, `trigger`, `symbol`, `direction`, `price`, `interval_seconds`, `cron`, `action`, `params`

- [ ] **Step 4: 新增 `remove_autonomous_rule` schema**

input_schema: `rule_id` (int, required)

- [ ] **Step 5: 实现所有 6 个 handlers，注册到 TOOL_HANDLERS**

- [ ] **Step 6: Commit**

```bash
git add tools/kucoin_tools.py
git commit -m "feat: v9 tools — start/stop/pause autonomous, status, add/remove rule"
```

---

## Task 4: 接入 agent.py

**Files:** `agent.py`

- [ ] **Step 1: 初始化 AutonomousAgent**

必须在其他 clients 初始化后，因为 AutonomousAgent 接受 clients dict：

```python
self._autonomous = AutonomousAgent(self, self._kucoin_clients)
self._kucoin_clients["autonomous"] = self._autonomous
```

- [ ] **Step 2: Commit**

```bash
git add agent.py main_agent.py
git commit -m "feat: v9 complete — AutonomousAgent wired into agent, banner updated to v9"
```

---

## Task 5: 验证

- [ ] **Step 1: 时间触发验证**

```
你: 每10秒帮我查一次 BTC 价格
```
期望：添加 interval rule，10s 后自动触发，stdout 可见

- [ ] **Step 2: 价格触发验证（mock 价格）**

```
你: BTC 跌到 80000 时帮我记一条日志
```
期望：添加 price rule，stream alert 已注册

- [ ] **Step 3: 状态查询**

```
你: 自主模式当前状态
```
期望：返回 monitoring，规则列表

---

## v9 Success Criteria

- [ ] 时间触发（interval + cron）通过 APScheduler 执行
- [ ] 价格触发通过 KuCoinStream callback，不轮询
- [ ] 价格 alert 触发后自动 re-arm（可多次触发）
- [ ] 所有自主执行通过 `_execute_with_risk()`，风控生效
- [ ] 规则和状态持久化到 `data/agent_state.yaml`，重启后恢复规则
- [ ] paused/circuit_broken 状态时规则跳过不执行
- [ ] APScheduler 不可用时优雅降级（时间触发不生效，价格触发仍正常）
