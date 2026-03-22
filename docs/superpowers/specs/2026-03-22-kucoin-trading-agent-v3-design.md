# Design: KuCoin Trading Agent v3 — Complete Execution Layer

**Date:** 2026-03-22
**Status:** IMPLEMENTED
**Version:** v3

---

## Goal

Extend the v2 agent with the full suite of order types supported by KuCoin:
stop orders, futures TP/SL, leverage/margin settings, and open-order queries.
After v3 the agent can handle any common trading instruction a user might give.

---

## New KuCoinClient Methods

| Method | Market | Description |
|--------|--------|-------------|
| `list_open_orders(symbol?)` | both | Fetch all open (unfilled) orders |
| `place_stop_order(symbol, side, stop_price, order_type, amount, price?)` | both | Stop-market or stop-limit order |
| `place_tpsl_order(symbol, side, amount, tp_price?, sl_price?)` | futures | Market open with TP/SL attached |
| `set_leverage(symbol, leverage)` | futures | Set leverage multiplier |
| `set_margin_mode(symbol, mode)` | futures | Set isolated or cross margin |

---

## New Agent Tools

| Tool | Requires confirmation |
|------|-----------------------|
| `list_open_orders` | No |
| `place_stop_order` | Yes |
| `place_tpsl_order` | Yes |
| `set_leverage` | No |
| `set_margin_mode` | No |

---

## Example Conversations

```
你: 帮我设个止损，BTC，止损价 80000，卖 0.001 BTC
Agent: 确认：现货 BTC/USDT 止损市价单，触发价 80,000，数量 0.001 BTC。确认下单吗？
你: 确认
Agent: 止损单已下，订单号 xxx，触发价 80,000

你: 我的挂单有哪些
Agent: 当前挂单（1 笔）:
       BTC/USDT sell stop_market 数量:0.001 触发价:80000

你: 合约开 BTC 多仓，1张，止盈 90000，止损 80000
Agent: 确认：合约 BTC/USDT:USDT 市价做多 1 张，止盈 90,000，止损 80,000。确认吗？
你: 确认
Agent: 开仓+TP/SL 已设置，订单号 xxx

你: 把 BTC 合约杠杆设成 10 倍
Agent: 杠杆已设置：BTC/USDT:USDT 10x
```

---

## Out of Scope

- OCO orders (complex, low priority — v3+ if needed)
- WebSocket real-time data (v4)
- Fills / PnL reporting (v5)
