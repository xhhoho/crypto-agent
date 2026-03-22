# Design: KuCoin Trading Agent v7 — Risk Management

**Date:** 2026-03-23
**Status:** IMPLEMENTED

---

## Goal

硬性风控护栏，每次下单前自动校验，熔断时 Agent 拒绝执行。

---

## Architecture

```
agent._execute_with_risk()
  └── RiskManager.check_order()   ← pre-order validation
        ├── circuit breaker check (sticky)
        ├── symbol whitelist
        ├── min order USDT
        ├── max position % of capital
        ├── max open orders
        └── max open positions (futures)
```

**拦截点**：`place_order` / `place_stop_order` / `place_tpsl_order` 三个下单工具调用前统一过 RiskManager，KuCoinClient 本身不做风控。

---

## Key Design Decisions

- **热更新**：修改 risk_config.yaml 后下次下单立即生效，无需重启
- **熔断 sticky**：触发后必须显式调用 `resume_trading` 才恢复
- **LLM 不能绕过**：RiskViolationError 返回给 Claude 作为工具结果，Claude 转告用户
- **余额校验失败不阻单**：balance API 挂了时，风控放行（可用性优先）

---

## New Agent Tools

`get_risk_status`, `resume_trading`, `emergency_close_all`

---

## Config (risk_config.yaml)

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
