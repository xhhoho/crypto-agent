# KuCoin Trading Agent v5 Implementation Plan — Order Lifecycle

> **For agentic workers:** Use superpowers:executing-plans to implement task-by-task.

**Goal:** 完整的订单生命周期感知：成交记录、历史交易、已实现盈亏、账户概览。

**Spec:** `docs/superpowers/specs/2026-03-23-kucoin-trading-agent-v5-design.md`

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `kucoin_client.py` | Modify | 新增 4 个方法 |
| `tools/kucoin_tools.py` | Modify | 新增 5 个工具 schema + handler |

---

## Task 1: KuCoinClient 新增方法

**Files:** `kucoin_client.py`

- [ ] **Step 1: 新增 `get_fills(symbol=None, limit=20)`**

调用 `fetch_my_trades(symbol, limit=limit)`。
返回字段：`fill_id`, `order_id`, `symbol`, `side`, `amount`, `price`, `cost`, `fee`, `fee_currency`, `timestamp`

- [ ] **Step 2: 新增 `get_trade_history(symbol=None, since=None, limit=50)`**

与 `get_fills` 类似，支持 `since`（毫秒时间戳）过滤。

- [ ] **Step 3: 新增 `get_realized_pnl(symbol=None)`**

仅 futures（spot 抛 NotImplementedError）。
调用 `fetch_ledger(symbol, limit=100)`，**不做 type 过滤**，直接 `sum(entry["amount"] for entry in ledger)`。
返回 `{"realized_pnl": float, "currency": str}`

- [ ] **Step 4: 新增 `get_account_overview()`**

spot: `fetch_balance()` → 按 asset 汇总 total equity
futures: `fetch_balance()` → 提取 equity, unrealizedPnl, availableMargin

- [ ] **Step 5: 验证语法**

```bash
python -m py_compile kucoin_client.py && echo "OK"
```

- [ ] **Step 6: Commit**

```bash
git add kucoin_client.py
git commit -m "feat: v5 KuCoinClient — get_fills, get_trade_history, get_realized_pnl, get_account_overview"
```

---

## Task 2: 工具定义（5 个新工具）

**Files:** `tools/kucoin_tools.py`

- [ ] **Step 1: 新增 `get_order` schema + handler**

input_schema: `market`, `order_id`, `symbol`。调用 `clients[market].get_order(...)`。

- [ ] **Step 2: 新增 `get_fills` schema + handler**

input_schema: `market`, `symbol` (optional), `limit` (default 20)

- [ ] **Step 3: 新增 `get_trade_history` schema + handler**

input_schema: `market`, `symbol` (optional), `limit` (default 50)

- [ ] **Step 4: 新增 `get_realized_pnl` schema + handler**

input_schema: `symbol` (optional)。仅 futures，调用 `clients["futures"].get_realized_pnl(...)`

- [ ] **Step 5: 新增 `get_account_overview` schema + handler**

input_schema: `market`

- [ ] **Step 6: 验证工具数量**

```bash
python -c "from tools.kucoin_tools import TOOL_SCHEMAS; print(f'{len(TOOL_SCHEMAS)} tools')"
```

期望：`15 tools`（v2:5 + v3:5 + v5:5）

- [ ] **Step 7: Commit**

```bash
git add tools/kucoin_tools.py
git commit -m "feat: v5 tools — get_order, get_fills, get_trade_history, get_realized_pnl, get_account_overview"
```

---

## Task 3: 验证

- [ ] **Step 1: 启动 agent 测试对话**

```
你: 我今天交易了哪些
```
期望：调用 `get_fills`，返回成交记录或"暂无成交"

```
你: 我现在账户净值多少
```
期望：调用 `get_account_overview`，返回权益信息

---

## v5 Success Criteria

- [ ] `get_fills` 返回含手续费的成交记录
- [ ] `get_realized_pnl` 不过滤 ledger type，不返回永远为 0 的结果
- [ ] `get_account_overview` spot/futures 分别返回合适字段
- [ ] spot 调用 `get_realized_pnl` 返回 NotImplementedError 的友好提示
