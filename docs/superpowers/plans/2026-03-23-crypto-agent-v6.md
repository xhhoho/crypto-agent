# KuCoin Trading Agent v6 Implementation Plan — Notifications

> **For agentic workers:** Use superpowers:executing-plans to implement task-by-task.

**Goal:** 重要事件主动推送到 Telegram / 飞书，无需盯屏幕。零额外依赖（stdlib urllib）。

**Spec:** `docs/superpowers/specs/2026-03-23-kucoin-trading-agent-v6-design.md`

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `notifier.py` | Create | `Notifier` 类 — Telegram + Feishu backends，rate limiting |
| `.env.example` | Modify | 新增 3 个通知相关变量 |
| `tools/kucoin_tools.py` | Modify | 新增 2 个工具 schema + handler |
| `agent.py` | Modify | 初始化 Notifier，注入 clients |

---

## Task 1: 创建 notifier.py

**Files:** `notifier.py`

- [ ] **Step 1: 设计 Notifier 类**

```python
class Notifier:
    def __init__(self) -> None:
        # 从 env 读取凭证
        self._telegram_token = os.getenv("TELEGRAM_BOT_TOKEN")
        self._telegram_chat = os.getenv("TELEGRAM_CHAT_ID")
        self._feishu_webhook = os.getenv("FEISHU_WEBHOOK_URL")
        # Rate limiting: max 10/min
        self._sent_times: list[float] = []
        self._lock = threading.Lock()
```

- [ ] **Step 2: 实现 send(message, level="INFO") → dict**

返回 `{"sent": int, "failed": int, "backends": list[str]}`

Level prefix: `ℹ️` INFO / `⚠️` WARNING / `🚨` CRITICAL

Rate check: 过去 60s 内发送数 >= 10 时静默跳过，不抛异常。

- [ ] **Step 3: 实现 Telegram backend**

```python
def _send_telegram(self, text: str) -> bool:
    # POST https://api.telegram.org/bot{token}/sendMessage
    # 使用 urllib.request，无额外依赖
    # 凭证缺失时 return False（静默跳过）
```

- [ ] **Step 4: 实现 Feishu backend**

```python
def _send_feishu(self, text: str) -> bool:
    # POST FEISHU_WEBHOOK_URL，body: {"msg_type": "text", "content": {"text": text}}
    # 凭证缺失时 return False
```

- [ ] **Step 5: 实现 get_status() → dict**

返回 backend 状态（哪些已配置）和过去 60s 已发送数

- [ ] **Step 6: 验证语法**

```bash
python -m py_compile notifier.py && echo "OK"
```

- [ ] **Step 7: Commit**

```bash
git add notifier.py
git commit -m "feat: v6 Notifier — Telegram + Feishu push, rate limiting, stdlib only"
```

---

## Task 2: .env.example + 工具

**Files:** `.env.example`, `tools/kucoin_tools.py`

- [ ] **Step 1: 更新 .env.example**

```env
# Notifications (optional)
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
FEISHU_WEBHOOK_URL=
```

- [ ] **Step 2: 新增 `send_notification` schema + handler**

input_schema: `message` (required), `level` (INFO/WARNING/CRITICAL, default INFO)

- [ ] **Step 3: 新增 `get_notification_status` schema + handler**

input_schema: 空。调用 `clients["notifier"].get_status()`

- [ ] **Step 4: Commit**

```bash
git add .env.example tools/kucoin_tools.py
git commit -m "feat: v6 tools — send_notification, get_notification_status"
```

---

## Task 3: 接入 agent.py

**Files:** `agent.py`

- [ ] **Step 1: 初始化 Notifier 并注入 clients**

```python
self._notifier = Notifier()
self._kucoin_clients["notifier"] = self._notifier
```

- [ ] **Step 2: Commit**

```bash
git add agent.py
git commit -m "feat: v6 complete — Notifier wired into agent"
```

---

## v6 Success Criteria

- [ ] 无 Telegram/Feishu 凭证时静默跳过，不报错，不阻塞
- [ ] 60s 内发送 10 条后触发 rate limit，返回跳过提示
- [ ] Level prefix 正确显示
- [ ] `get_notification_status` 返回哪些 backend 已配置
- [ ] 使用 stdlib `urllib.request`，不引入新依赖
