"""Notifier — push notifications via Telegram Bot and/or Feishu Webhook.

Supports two backends (either or both can be configured):
  - Telegram: set TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID in .env
  - Feishu:   set FEISHU_WEBHOOK_URL in .env

Rate limiting: at most MAX_PER_MINUTE messages per minute across all backends.
If credentials are missing, that backend is silently skipped.

Usage:
    notifier = Notifier()
    notifier.send("BTC/USDT 限价单 84000 已成交", level="INFO")
    notifier.send("止损触发，已平仓", level="WARNING")
    notifier.send("API 认证失败，请检查密钥", level="CRITICAL")
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections import deque
from enum import Enum


MAX_PER_MINUTE = 10  # global rate limit


class Level(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


# Emoji prefix by level
_LEVEL_PREFIX = {
    Level.INFO: "ℹ️",
    Level.WARNING: "⚠️",
    Level.CRITICAL: "🚨",
}


class Notifier:
    """Send push notifications with rate limiting.

    Backends are enabled automatically when the relevant env vars are set.
    Missing credentials → backend skipped, no exception raised.
    """

    def __init__(self) -> None:
        self._tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        self._tg_chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
        self._feishu_url = os.getenv("FEISHU_WEBHOOK_URL", "")

        # Rate limiting: timestamps of recent sends
        self._sent_at: deque[float] = deque()

        self._enabled_backends = []
        if self._tg_token and self._tg_chat_id:
            self._enabled_backends.append("telegram")
        if self._feishu_url:
            self._enabled_backends.append("feishu")

    # ── Public interface ──────────────────────────────────────────────────────

    def send(self, message: str, level: str = "INFO") -> dict:
        """Send a notification to all configured backends.

        Args:
            message: Notification text (plain text, no markdown needed)
            level:   "INFO" | "WARNING" | "CRITICAL"

        Returns:
            dict: {"sent": int, "skipped": int, "errors": list[str]}
              sent    — number of backends that succeeded
              skipped — rate-limited or no backends configured
              errors  — list of error strings from failed sends
        """
        lv = Level(level.upper()) if level.upper() in Level._value2member_map_ else Level.INFO

        if not self._enabled_backends:
            return {"sent": 0, "skipped": 1, "errors": [], "reason": "no backends configured"}

        if not self._check_rate_limit():
            return {"sent": 0, "skipped": 1, "errors": [], "reason": "rate limited"}

        prefix = _LEVEL_PREFIX[lv]
        full_message = f"{prefix} [{lv.value}] {message}"

        sent = 0
        errors = []

        for backend in self._enabled_backends:
            try:
                if backend == "telegram":
                    self._send_telegram(full_message)
                elif backend == "feishu":
                    self._send_feishu(full_message)
                sent += 1
            except Exception as e:
                errors.append(f"{backend}: {e}")

        if sent > 0:
            self._record_send()

        return {"sent": sent, "skipped": 0, "errors": errors}

    def is_configured(self) -> bool:
        """Return True if at least one backend is configured."""
        return bool(self._enabled_backends)

    def status(self) -> str:
        """Return a human-readable status string."""
        if not self._enabled_backends:
            return "未配置（设置 TELEGRAM_BOT_TOKEN/FEISHU_WEBHOOK_URL 启用）"
        return f"已配置后端: {', '.join(self._enabled_backends)}"

    # ── Rate limiting ─────────────────────────────────────────────────────────

    def _check_rate_limit(self) -> bool:
        """Return True if we're within rate limit."""
        now = time.time()
        # Drop timestamps older than 60s
        while self._sent_at and now - self._sent_at[0] > 60:
            self._sent_at.popleft()
        return len(self._sent_at) < MAX_PER_MINUTE

    def _record_send(self) -> None:
        self._sent_at.append(time.time())

    # ── Telegram backend ──────────────────────────────────────────────────────

    def _send_telegram(self, text: str) -> None:
        url = f"https://api.telegram.org/bot{self._tg_token}/sendMessage"
        payload = json.dumps({"chat_id": self._tg_chat_id, "text": text}).encode()
        req = urllib.request.Request(
            url, data=payload, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read())
            if not result.get("ok"):
                raise RuntimeError(f"Telegram API error: {result}")

    # ── Feishu backend ────────────────────────────────────────────────────────

    def _send_feishu(self, text: str) -> None:
        payload = json.dumps({"msg_type": "text", "content": {"text": text}}).encode()
        req = urllib.request.Request(
            self._feishu_url,
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read())
            if result.get("code", 0) != 0:
                raise RuntimeError(f"Feishu API error: {result}")
