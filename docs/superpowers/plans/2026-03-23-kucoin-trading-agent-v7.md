# KuCoin Trading Agent v7 Implementation Plan — Risk Management

> **For agentic workers:** Use superpowers:executing-plans to implement task-by-task.

**Goal:** 硬性风控护栏：下单前自动校验，触发熔断时 Agent 拒绝执行，配置热更新。

**Spec:** `docs/superpowers/specs/2026-03-23-kucoin-trading-agent-v7-design.md`

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `risk_config.yaml` | Create | 风控参数（热更新） |
| `risk_manager.py` | Create | `RiskManager` — pre-order 校验 + circuit breaker |
| `tools/kucoin_tools.py` | Modify | 新增 3 个工具 schema + handler |
| `agent.py` | Modify | 用 `_execute_with_risk()` 拦截下单工具 |

---

## Task 1: 创建 risk_config.yaml

**Files:** `risk_config.yaml`

- [ ] **Step 1: 创建 risk_config.yaml**

```yaml
max_position_pct: 20.0       # 单笔买入不超过总资金 20%
max_open_orders: 10
max_open_positions: 5
symbol_whitelist: []          # 空 = 不限
min_order_usdt: 1.0
max_session_loss_usdt: 500.0
max_consecutive_losses: 5
emergency_close_enabled: true
```

- [ ] **Step 2: Commit**

```bash
git add risk_config.yaml
git commit -m "feat: v7 risk_config.yaml — default risk parameters"
```

---

## Task 2: 创建 risk_manager.py

**Files:** `risk_manager.py`

- [ ] **Step 1: 定义 RiskConfig dataclass 和异常**

```python
class RiskViolationError(Exception): ...
class CircuitBreakerError(RiskViolationError): ...

@dataclass
class RiskConfig:
    max_position_pct: float = 20.0
    max_open_orders: int = 10
    max_open_positions: int = 5
    symbol_whitelist: list[str] = field(default_factory=list)
    min_order_usdt: float = 1.0
    max_session_loss_usdt: float = 500.0
    max_consecutive_losses: int = 5
    emergency_close_enabled: bool = True
```

- [ ] **Step 2: 实现 RiskManager.__init__ + _reload_config()**

`__init__`: 初始化 `_circuit_broken`, `_session_loss_usdt`, `_consecutive_losses`
`_reload_config()`: 检查 yaml mtime，有变化则重新 load（热更新，每次 check_order 前调用）

- [ ] **Step 3: 实现 check_order(market, symbol, side, order_type, amount, price, clients)**

按顺序执行：
1. 熔断器检查（sticky，抛 CircuitBreakerError）
2. symbol 白名单
3. min_order_usdt（price != None 时才检查）
4. max_position_pct（side=="buy" 时检查，balance API 失败不阻单）
5. max_open_orders（API 失败不阻单）
6. max_open_positions（futures only，API 失败不阻单）

- [ ] **Step 4: 实现 record_trade_result(pnl)**

pnl < 0：累计 `_session_loss_usdt`，`_consecutive_losses += 1`
pnl >= 0：重置 `_consecutive_losses`
检查是否触发熔断（超过 max_session_loss_usdt 或 max_consecutive_losses）

- [ ] **Step 5: 实现 resume() / emergency_close_all(clients) / get_status()**

`resume()`: 重置 `_circuit_broken`
`emergency_close_all`: 撤所有挂单 + 平所有合约持仓（market reduceOnly）
`get_status()`: 返回当前风控状态 dict

- [ ] **Step 6: 验证语法**

```bash
python -m py_compile risk_manager.py && echo "OK"
```

- [ ] **Step 7: Commit**

```bash
git add risk_manager.py
git commit -m "feat: v7 RiskManager — pre-order checks, sticky circuit breaker, hot-reload config"
```

---

## Task 3: 工具 + agent 接入

**Files:** `tools/kucoin_tools.py`, `agent.py`

- [ ] **Step 1: 新增 `get_risk_status` schema + handler**

- [ ] **Step 2: 新增 `resume_trading` schema + handler**

- [ ] **Step 3: 新增 `emergency_close_all` schema + handler**

description 注明极其危险，需用户明确确认。

- [ ] **Step 4: 新增 `record_trade_result` schema + handler**

input_schema: `pnl` (number)。返回当前累计亏损和连续亏损次数。

- [ ] **Step 5: agent.py 新增 _execute_with_risk()**

```python
ORDER_TOOLS = {"place_order", "place_stop_order", "place_tpsl_order"}
def _execute_with_risk(self, tool_name, tool_input) -> str:
    if tool_name in ORDER_TOOLS:
        try:
            self._risk.check_order(...)
        except RiskViolationError as e:
            return f"🚫 风控拦截：{e}"
    result = execute_tool(tool_name, tool_input, self._kucoin_clients)
    if tool_name in ORDER_TOOLS and not result.startswith("错误"):
        self._store.log_trade(...)  # v8 会用到
    return result
```

- [ ] **Step 6: agent.py 初始化 RiskManager 并注入 clients**

```python
self._risk = RiskManager()
self._kucoin_clients["risk"] = self._risk
```

chat() 中所有工具调用改用 `_execute_with_risk()`

- [ ] **Step 7: Commit**

```bash
git add tools/kucoin_tools.py agent.py
git commit -m "feat: v7 complete — RiskManager wired, _execute_with_risk intercepts order tools"
```

---

## Task 4: 验证

- [ ] **Step 1: 验证风控拦截**

修改 `risk_config.yaml`：`min_order_usdt: 99999`，尝试下单，期望被拦截并返回中文提示。

- [ ] **Step 2: 验证热更新**

运行中修改 yaml，再次下单，新配置立即生效。

- [ ] **Step 3: 恢复正常配置，Commit**

```bash
git add risk_config.yaml
git commit -m "feat: v7 complete — risk management verified"
```

---

## v7 Success Criteria

- [ ] `check_order` 的 6 层检查全部生效
- [ ] 熔断触发后所有下单被拒，`resume_trading` 可恢复
- [ ] risk_config.yaml 修改后下次下单立即热加载
- [ ] balance API 失败时不阻单（可用性优先）
- [ ] `emergency_close_all` 需用户明确确认
- [ ] Claude 收到 RiskViolationError 后用中文转告用户
