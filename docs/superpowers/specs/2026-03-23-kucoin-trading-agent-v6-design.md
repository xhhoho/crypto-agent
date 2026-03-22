# Design: KuCoin Trading Agent v6 — Notifications

**Date:** 2026-03-23
**Status:** IMPLEMENTED

---

## Goal

重要事件主动推送，不需要盯着屏幕。

---

## Architecture

```
Notifier
├── Telegram backend  (TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID)
└── Feishu backend    (FEISHU_WEBHOOK_URL)
```

**零额外依赖**：用 stdlib `urllib.request`，不引入 `python-telegram-bot`。

---

## Design Decisions

- 缺少凭证 → 该 backend 静默跳过，不抛异常
- Rate limiting：全局每分钟最多 10 条，防刷屏
- Level prefix：ℹ️ INFO / ⚠️ WARNING / 🚨 CRITICAL
- 凭证通过 .env 注入，不硬编码

---

## New Agent Tools

`send_notification`, `get_notification_status`

---

## Config (.env)

```
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
FEISHU_WEBHOOK_URL=
```
