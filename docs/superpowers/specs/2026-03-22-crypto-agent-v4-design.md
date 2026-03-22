# Design: KuCoin Trading Agent v4 — Real-time Data (WebSocket)

**Date:** 2026-03-22
**Status:** IMPLEMENTED
**Version:** v4

---

## Goal

Add WebSocket real-time price feeds so the agent can monitor prices and fire
price alerts automatically — without polling. After v4 the agent can say
"tell me when BTC drops below 80,000" and the terminal will alert you
automatically while you do other things.

---

## Architecture

```
main_agent.py (sync CLI loop)
  └── TradingAgent
        ├── Claude API (sync, tool use)
        ├── KuCoinClient × 2 (spot + futures, REST)
        └── KuCoinStream (background daemon thread)
              └── asyncio event loop
                    ├── ccxt.pro.kucoin (WebSocket)
                    └── ccxt.pro.kucoinfutures (WebSocket)
                          watch_ticker() per subscribed symbol
                          → _check_alerts() → print to stdout
```

### Thread Safety

- Alert list protected by `threading.Lock`
- Coroutines dispatched via `asyncio.run_coroutine_threadsafe()`
- Alert fires print directly to stdout (no queue needed for simple CLI use)

---

## New Components

### `stream.py` — `KuCoinStream`

| Method | Description |
|--------|-------------|
| `start()` | Start background thread + event loop |
| `stop()` | Graceful shutdown |
| `add_price_alert(symbol, price, direction)` | Register alert, returns ID |
| `remove_alert(alert_id)` | Cancel alert |
| `list_alerts()` | Returns list of PriceAlert dataclasses |
| `get_latest_price(symbol)` | Last seen price for a symbol |

Reconnect: exponential backoff starting at 1s, capped at 60s.

---

## New Agent Tools

| Tool | Description |
|------|-------------|
| `set_price_alert` | Register a price alert (above/below threshold) |
| `list_price_alerts` | Show all current alerts and their status |
| `cancel_price_alert` | Remove an alert by ID |

Tools reference `clients["stream"]` (KuCoinStream instance).

---

## Example Conversations

```
你: BTC 跌到 80000 告诉我
Agent: 好的，已设置价格提醒 [ID:1]，BTC/USDT 跌破 80,000 时终端会立即提醒你。

[若干分钟后，自动打印]
⚠️  价格提醒 [1]：BTC/USDT 当前 79,950.00，已下跌至 80000.00

你: 我现在有哪些提醒？
Agent: 当前价格提醒:
  [1] BTC/USDT 下跌至 80000.00  (已触发)

你: 取消提醒1
Agent: 价格提醒 [1] 已取消
```

---

## Out of Scope

- Private WebSocket channels (order fills, account events) — v5
- Level2 order book streaming — v5
- Multiple exchange WebSocket — v9
