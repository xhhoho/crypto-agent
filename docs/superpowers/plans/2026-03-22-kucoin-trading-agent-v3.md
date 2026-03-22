# KuCoin Trading Agent v3 Implementation Plan — Complete Execution Layer

> **For agentic workers:** Use superpowers:executing-plans to implement task-by-task.

**Goal:** 扩展 v2 的 agent，新增止损单、合约 TP/SL、杠杆/保证金设置、挂单查询，覆盖所有常见交易指令。

**Spec:** `docs/superpowers/specs/2026-03-22-kucoin-trading-agent-v3-design.md`

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `kucoin_client.py` | Modify | 新增 5 个方法 |
| `tools/kucoin_tools.py` | Modify | 新增 5 个工具 schema + handler |
| `main_agent.py` | Modify | Banner 更新为 v3 |

---

## Task 1: KuCoinClient 新增方法

**Files:** `kucoin_client.py`

- [ ] **Step 1: 新增 `list_open_orders(symbol=None)`**

返回字段：`order_id`, `symbol`, `side`, `type`, `amount`, `price`, `status`, `timestamp`

```python
def list_open_orders(self, symbol: str | None = None) -> list[dict]:
    raw = self._exchange.fetch_open_orders(symbol)
    return [{"order_id": o["id"], "symbol": o["symbol"], "side": o["side"],
             "type": o["type"], "amount": o["amount"], "price": o["price"],
             "status": o["status"], "timestamp": o["datetime"]} for o in raw]
```

- [ ] **Step 2: 新增 `place_stop_order(symbol, side, stop_price, order_type, amount, price=None)`**

spot/futures 通用。通过 `params={"stopPrice": stop_price}` 传给 ccxt。

- [ ] **Step 3: 新增 `place_tpsl_order(symbol, side, amount, tp_price=None, sl_price=None)`**

仅 futures。市价开仓 + 附带 TP/SL。通过 `params={"takeProfitPrice": tp_price, "stopLossPrice": sl_price}`。

- [ ] **Step 4: 新增 `set_leverage(symbol, leverage)`**

调用 `self._exchange.set_leverage(leverage, symbol)`。仅 futures。

- [ ] **Step 5: 新增 `set_margin_mode(symbol, mode)`**

`mode` 为 `"isolated"` 或 `"cross"`。调用 `self._exchange.set_margin_mode(mode, symbol)`。

- [ ] **Step 6: 验证方法可调用**

```bash
python -c "from kucoin_client import KuCoinClient; print('v3 methods OK')"
```

- [ ] **Step 7: Commit**

```bash
git add kucoin_client.py
git commit -m "feat: v3 KuCoinClient — list_open_orders, place_stop_order, place_tpsl_order, set_leverage, set_margin_mode"
```

---

## Task 2: 工具定义（5 个新工具）

**Files:** `tools/kucoin_tools.py`

- [ ] **Step 1: 在 TOOL_SCHEMAS 新增 `list_open_orders`**

input_schema: `market` (required), `symbol` (optional)

- [ ] **Step 2: 在 TOOL_SCHEMAS 新增 `place_stop_order`**

input_schema: `market`, `symbol`, `side`, `stop_price`, `order_type` (stop_market/stop_limit), `amount`, `price` (optional)。加确认警告。

- [ ] **Step 3: 在 TOOL_SCHEMAS 新增 `place_tpsl_order`**

input_schema: `symbol`, `side`, `amount`, `tp_price` (optional), `sl_price` (optional)。仅 futures。加确认警告。

- [ ] **Step 4: 在 TOOL_SCHEMAS 新增 `set_leverage`**

input_schema: `symbol`, `leverage` (int)

- [ ] **Step 5: 在 TOOL_SCHEMAS 新增 `set_margin_mode`**

input_schema: `symbol`, `mode` (isolated/cross)

- [ ] **Step 6: 实现所有 handler 并注册到 TOOL_HANDLERS**

每个 handler: `(clients, tool_input) → str`，捕获 ccxt 异常返回中文描述。

- [ ] **Step 7: 验证工具数量**

```bash
python -c "from tools.kucoin_tools import TOOL_SCHEMAS; print(f'{len(TOOL_SCHEMAS)} tools')"
```

期望输出：`10 tools`（v2 5 个 + v3 5 个）

- [ ] **Step 8: Commit**

```bash
git add tools/kucoin_tools.py
git commit -m "feat: v3 tools — stop orders, tpsl, leverage, margin mode, open orders"
```

---

## Task 3: Banner + 验证

- [ ] **Step 1: 更新 main_agent.py banner 为 v3**

- [ ] **Step 2: 端到端验证**

启动 agent，依次测试：
1. "我现在有哪些挂单" → `list_open_orders`
2. "帮我设个止损，BTC，止损价80000，卖0.001" → 确认流程 → `place_stop_order`
3. "把BTC合约杠杆设成10倍" → `set_leverage`

- [ ] **Step 3: Commit**

```bash
git add main_agent.py
git commit -m "feat: v3 complete — full execution layer with stop orders, TP/SL, leverage"
```

---

## v3 Success Criteria

- [ ] `list_open_orders` 无需确认直接返回挂单列表
- [ ] `place_stop_order` 需用户确认后执行，返回订单号
- [ ] `place_tpsl_order` 仅 futures，确认后执行
- [ ] `set_leverage` / `set_margin_mode` 无需确认，返回设置结果
- [ ] 所有 ccxt 异常转换为中文错误描述
