# Design: KuCoin Trading Agent v9 — Autonomous Loop

**Date:** 2026-03-23
**Status:** IMPLEMENTED

---

## Goal

Agent 不再被动等待，能独立运行、主动监控市场、按规则触发行动。

---

## Architecture

```
AutonomousAgent (background)
├── APScheduler (time triggers)
│   ├── IntervalTrigger  — "every N seconds"
│   └── CronTrigger      — "daily 08:00"
├── KuCoinStream (price triggers)
│   └── add_price_alert() → fire_rule() on threshold cross
└── State machine
    idle → monitoring → executing → monitoring
                      → paused
                      → circuit_broken
```

**所有自主执行必须过 v7 RiskManager**（circuit breaker 同样生效）。
**每次执行通过 v6 Notifier 推送**（如已配置）。
**执行记录写入 v8 PersistenceStore**（audit trail）。

---

## State Persistence

规则和状态持久化到 `data/agent_state.yaml`，重启后自动恢复规则（但不恢复 running 状态，需手动 start）。

---

## Rule Schema

```yaml
id: 1
name: "BTC跌破8万挂买单"
trigger: price          # time | price
symbol: BTC/USDT
direction: below
price: 80000.0
action: place_order
params:
  market: spot
  symbol: BTC/USDT
  side: buy
  order_type: limit
  amount: 0.001
  price: 80000
enabled: true
fire_count: 0
```

---

## New Agent Tools

`start_autonomous`, `stop_autonomous`, `pause_autonomous`,
`get_autonomous_status`, `add_autonomous_rule`, `remove_autonomous_rule`

---

## Example

```
你: 帮我盯着 BTC，跌到 80000 就挂个限价买单 0.001
Agent: 规则已添加 [ID:1]，价格触发，BTC/USDT 跌破 80000 时自动挂单

你: 启动自主模式
Agent: 自主模式已启动，开始监控规则

[若干分钟后，自动执行 + Telegram 推送]
⚡ 自主执行 [BTC跌破8万挂买单]: 下单成功，订单号 xxx
```
