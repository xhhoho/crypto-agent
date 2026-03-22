# Design: KuCoin Trading Agent v5 — Order Lifecycle

**Date:** 2026-03-23
**Status:** IMPLEMENTED

---

## Goal

完整的订单生命周期感知：从下单到成交到盈亏，Agent 全程可查询和报告。

---

## New KuCoinClient Methods

| Method | Description |
|--------|-------------|
| `get_fills(symbol?, limit)` | 近期成交记录含手续费 |
| `get_trade_history(symbol?, since?, limit)` | 历史成交，支持时间过滤 |
| `get_realized_pnl(symbol?)` | 合约已实现盈亏（via fetch_ledger） |
| `get_account_overview()` | 净值、可用资金、未实现盈亏、持仓数 |

注：`get_order` / `get_order_history` 已在 v3 加入。

---

## New Agent Tools (18 total after v5)

`get_order`, `get_fills`, `get_trade_history`, `get_realized_pnl`, `get_account_overview`

---

## Example

```
你: 我今天交易盈亏怎么样？
Agent: 今日成交 3 笔，买 2 卖 1，手续费合计 0.0024 USDT

你: 我现在账户净值多少？
Agent: 现货账户 USDT 总额 1,234.56，可用 1,000.00，冻结 234.56，持有 3 种资产
```
