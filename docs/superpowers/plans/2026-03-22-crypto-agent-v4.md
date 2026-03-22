# KuCoin Trading Agent v4 Implementation Plan — Real-time Data (WebSocket)

> **For agentic workers:** Use superpowers:executing-plans to implement task-by-task.

**Goal:** 新增 WebSocket 实时价格流，支持价格提醒，无需轮询。Agent 可以"跌到80000通知我"并自动触发。

**Spec:** `docs/superpowers/specs/2026-03-22-kucoin-trading-agent-v4-design.md`

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `stream.py` | Create | `KuCoinStream` — 后台 daemon 线程 + asyncio 事件循环 |
| `tools/kucoin_tools.py` | Modify | 新增 3 个工具 schema + handler |
| `agent.py` | Modify | 注入 `stream` 到 clients，start/stop_stream 方法 |
| `main_agent.py` | Modify | 启动/关闭 stream，banner 更新为 v4 |

---

## Task 1: 创建 stream.py

**Files:** `stream.py`

- [ ] **Step 1: 定义 PriceAlert dataclass**

```python
@dataclass
class PriceAlert:
    id: int
    symbol: str
    price: float
    direction: str  # "above" | "below"
    fired: bool = False
    callback: object = field(default=None, repr=False)
```

- [ ] **Step 2: 实现 KuCoinStream.__init__**

初始化：`_running`, `_loop`, `_thread`, `_spot`, `_futures`, `_watch_tasks`, `_alerts`, `_alert_lock`, `_next_id`, `_latest`

- [ ] **Step 3: 实现 start() / stop()**

`start()`: 新建 daemon thread，`_run_loop` 为入口。
`stop()`: 设 `_running=False`，`call_soon_threadsafe(loop.stop)`，`thread.join(timeout=5)`

- [ ] **Step 4: 实现 _run_loop() / _async_main()**

`_run_loop`: 新建 event loop，`run_until_complete(_async_main())`
`_async_main`: 初始化 ccxtpro spot/futures，`while _running: await asyncio.sleep(0.5)`，finally close 两个 exchange

- [ ] **Step 5: 实现 add_price_alert() / remove_alert() / list_alerts()**

`add_price_alert(symbol, price, direction, callback=None) → int`
线程安全（`_alert_lock`），调用 `_subscribe(symbol)`，返回 alert ID。

- [ ] **Step 6: 实现 _subscribe() / _watch_ticker_loop()**

`_subscribe`: 若已有 active task 则跳过，否则 `run_coroutine_threadsafe(_watch_ticker_loop(...))`
`_watch_ticker_loop`: `while _running: ticker = await exchange.watch_ticker(symbol)` → 更新 `_latest` → `_check_alerts()`，指数退避重连

- [ ] **Step 7: 实现 _check_alerts()**

遍历 alerts，条件满足 → `alert.fired=True`，print 提醒，若有 callback 则 daemon thread 调用

- [ ] **Step 8: 验证语法**

```bash
python -m py_compile stream.py && echo "OK"
```

- [ ] **Step 9: Commit**

```bash
git add stream.py
git commit -m "feat: v4 KuCoinStream — WebSocket price feed with price alerts, daemon thread"
```

---

## Task 2: 新增 3 个 agent 工具

**Files:** `tools/kucoin_tools.py`

- [ ] **Step 1: 新增 `set_price_alert` schema**

input_schema: `symbol` (required), `price` (required), `direction` (above/below, required)

- [ ] **Step 2: 新增 `list_price_alerts` schema**

input_schema: 空

- [ ] **Step 3: 新增 `cancel_price_alert` schema**

input_schema: `alert_id` (int, required)

- [ ] **Step 4: 实现 handler**

`handle_set_price_alert`: `clients["stream"].add_price_alert(...)` → 返回 ID 确认
`handle_list_price_alerts`: `clients["stream"].list_alerts()` → 格式化列表
`handle_cancel_price_alert`: `clients["stream"].remove_alert(id)` → 确认或"未找到"

- [ ] **Step 5: Commit**

```bash
git add tools/kucoin_tools.py
git commit -m "feat: v4 tools — set/list/cancel price alerts via KuCoinStream"
```

---

## Task 3: 接入 agent.py + main_agent.py

**Files:** `agent.py`, `main_agent.py`

- [ ] **Step 1: agent.py 初始化 KuCoinStream 并注入 clients**

```python
self._stream = KuCoinStream(config)
self._kucoin_clients["stream"] = self._stream
```

新增 `start_stream()` / `stop_stream()` 方法。

- [ ] **Step 2: main_agent.py 启动/关闭 stream**

`main()` 函数：`agent.start_stream()` 在进入循环前调用，`finally: agent.stop_stream()`

- [ ] **Step 3: Commit**

```bash
git add agent.py main_agent.py
git commit -m "feat: v4 complete — WebSocket stream wired into agent, start/stop on CLI lifecycle"
```

---

## Task 4: 端到端验证

- [ ] **Step 1: 启动 agent，验证 stream 已启动**

```
你: BTC 跌到 80000 告诉我
```
期望：返回 alert ID，stream 后台订阅 BTC/USDT

- [ ] **Step 2: 验证 list_alerts**

```
你: 我现在有哪些价格提醒
```
期望：返回 `[1] BTC/USDT 下跌至 80000.00 (等待中)`

- [ ] **Step 3: 验证 cancel_price_alert**

```
你: 取消提醒1
```
期望：返回已取消确认

---

## v4 Success Criteria

- [ ] `KuCoinStream.start()` 不阻塞主线程
- [ ] 价格提醒 ID 单调递增，线程安全
- [ ] alert 触发时 print 到 stdout，不丢失
- [ ] callback 机制就位（v9 autonomous 需要）
- [ ] `stop()` 后 5s 内 thread.join 成功
- [ ] ccxtpro 连接失败时指数退避重连，不 crash
