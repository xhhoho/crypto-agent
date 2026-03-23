"""AutonomousAgent — runs rules autonomously in a background thread.

Supports three trigger types:
  - time:   "every 5m", "daily 08:00" — APScheduler cron/interval
  - price:  "BTC/USDT below 80000" — fires via ExchangeStream price alerts
  - event:  "on_order_fill" — hook called after a successful trade

State machine (persisted to data/agent_state.yaml):
  idle → monitoring → executing → idle
                    → paused
                    → circuit_broken (requires resume)

Rules are stored in data/agent_state.yaml and restored on restart.

Usage:
    auto = AutonomousAgent(agent, clients, store)
    auto.start()

    auto.add_rule({
        "id": "btc_dip_buy",
        "trigger": "price",
        "symbol": "BTC/USDT",
        "direction": "below",
        "price": 80000.0,
        "action": "place_order",
        "params": {"market": "spot", "symbol": "BTC/USDT", "side": "buy",
                   "order_type": "limit", "amount": 0.001, "price": 80000},
    })

    auto.stop()
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import yaml
    _YAML_AVAILABLE = True
except ImportError:
    _YAML_AVAILABLE = False

try:
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger
    from apscheduler.triggers.interval import IntervalTrigger
    _APS_AVAILABLE = True
except ImportError:
    _APS_AVAILABLE = False


STATE_FILE = Path("data/agent_state.yaml")
_VALID_STATES = {"idle", "monitoring", "executing", "paused", "circuit_broken"}


class AutonomousAgent:
    """Background agent that executes rules based on time/price/event triggers.

    All rules are persisted to data/agent_state.yaml and restored on restart.
    Each rule execution goes through the RiskManager — circuit breaker applies.
    """

    def __init__(self, agent: Any, clients: dict) -> None:
        """
        Args:
            agent:   TradingAgent instance (for execute_tool access)
            clients: Shared clients dict (spot, futures, risk, notifier, store)
        """
        self._agent = agent
        self._clients = clients
        self._state = "idle"
        self._rules: list[dict] = []
        self._lock = threading.RLock()
        self._scheduler: Any = None
        self._running = False
        self._next_rule_id = 1

        self._load_state()

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def start(self) -> None:
        """Start the autonomous loop (idempotent)."""
        if self._running:
            return
        self._running = True

        if _APS_AVAILABLE:
            self._scheduler = BackgroundScheduler(timezone="UTC")
            self._scheduler.start()

        self._set_state("monitoring")
        self._restore_rules()
        self._save_state()

    def stop(self) -> None:
        """Stop the autonomous loop."""
        self._running = False
        if self._scheduler:
            self._scheduler.shutdown(wait=False)
            self._scheduler = None
        self._set_state("idle")
        self._save_state()

    def pause(self) -> None:
        """Pause rule execution (rules remain registered, won't fire)."""
        self._set_state("paused")
        self._save_state()

    def resume(self) -> None:
        """Resume from paused or circuit_broken state."""
        self._set_state("monitoring")
        self._save_state()

    # ── Rule management ───────────────────────────────────────────────────────

    def add_rule(self, rule: dict) -> int:
        """Register a new autonomous rule.

        Rule schema:
          id (auto-assigned), name, trigger (time|price|event),
          For time trigger:   interval_seconds OR cron (e.g. "0 8 * * *")
          For price trigger:  symbol, direction (above|below), price (float)
          For event trigger:  event (on_order_fill)
          action: tool name to call (e.g. "place_order", "send_notification")
          params: dict of tool input params
          enabled: bool (default True)

        Returns:
            Rule ID
        """
        with self._lock:
            rule_id = self._next_rule_id
            self._next_rule_id += 1
            rule = {**rule, "id": rule_id, "enabled": rule.get("enabled", True),
                    "created_at": _now(), "fire_count": 0}
            self._rules.append(rule)

        self._register_rule(rule)
        self._save_state()
        return rule_id

    def remove_rule(self, rule_id: int) -> bool:
        """Remove a rule by ID. Returns True if found."""
        with self._lock:
            for i, r in enumerate(self._rules):
                if r["id"] == rule_id:
                    self._rules.pop(i)
                    if self._scheduler:
                        try:
                            self._scheduler.remove_job(f"rule_{rule_id}")
                        except Exception:
                            pass
                    self._save_state()
                    return True
        return False

    def list_rules(self) -> list[dict]:
        """Return a copy of all rules."""
        with self._lock:
            return list(self._rules)

    def get_status(self) -> dict:
        """Return current autonomous agent status."""
        with self._lock:
            return {
                "state": self._state,
                "running": self._running,
                "rule_count": len(self._rules),
                "rules": [
                    {"id": r["id"], "name": r.get("name", "unnamed"),
                     "trigger": r.get("trigger"), "enabled": r.get("enabled"),
                     "fire_count": r.get("fire_count", 0)}
                    for r in self._rules
                ],
            }

    # ── Rule execution ────────────────────────────────────────────────────────

    def fire_rule(self, rule: dict) -> str:
        """Execute a rule's action. Called by scheduler or price alert."""
        if self._state in ("paused", "circuit_broken", "idle"):
            return f"跳过规则 {rule.get('id')} — 当前状态: {self._state}"

        self._set_state("executing")
        try:
            action = rule.get("action")
            params = rule.get("params", {})
            result = self._agent._execute_with_risk(action, params)

            with self._lock:
                rule["fire_count"] = rule.get("fire_count", 0) + 1
                rule["last_fired"] = _now()

            # Notify
            notifier = self._clients.get("notifier")
            name = rule.get("name", f"规则{rule.get('id')}")
            if notifier:
                notifier.send(f"⚡ 自主执行 [{name}]: {result[:100]}", level="INFO")

            # Log to persistence
            store = self._clients.get("store")
            if store:
                store.log_message("autonomous", f"规则[{name}]触发: {result[:200]}")

            self._save_state()
            return result
        except Exception as e:
            return f"规则执行失败: {e}"
        finally:
            if self._state == "executing":
                self._set_state("monitoring")

    # ── Internal ──────────────────────────────────────────────────────────────

    def _set_state(self, state: str) -> None:
        if state in _VALID_STATES:
            self._state = state

    def _register_rule(self, rule: dict) -> None:
        """Register a rule with the appropriate backend."""
        if not rule.get("enabled", True):
            return

        trigger = rule.get("trigger")
        rule_id = rule["id"]

        if trigger == "time" and self._scheduler:
            if "interval_seconds" in rule:
                self._scheduler.add_job(
                    lambda r=rule: self.fire_rule(r),
                    IntervalTrigger(seconds=rule["interval_seconds"]),
                    id=f"rule_{rule_id}",
                    replace_existing=True,
                )
            elif "cron" in rule:
                parts = rule["cron"].split()
                if len(parts) == 5:
                    self._scheduler.add_job(
                        lambda r=rule: self.fire_rule(r),
                        CronTrigger(
                            minute=parts[0], hour=parts[1],
                            day=parts[2], month=parts[3], day_of_week=parts[4]
                        ),
                        id=f"rule_{rule_id}",
                        replace_existing=True,
                    )

        elif trigger == "price":
            stream = self._clients.get("stream")
            if stream:
                symbol = rule.get("symbol", "BTC/USDT")
                price = rule.get("price", 0)
                direction = rule.get("direction", "below")

                def price_callback(r=rule, sym=symbol, p=price, d=direction):
                    self.fire_rule(r)
                    # Re-arm: register a fresh price alert so the rule can fire again
                    s = self._clients.get("stream")
                    if s and self._running:
                        new_id = s.add_price_alert(sym, p, d, callback=price_callback)
                        r["_stream_alert_id"] = new_id

                alert_id = stream.add_price_alert(symbol, price, direction, callback=price_callback)
                rule["_stream_alert_id"] = alert_id

    def _restore_rules(self) -> None:
        """Re-register all loaded rules with their backends."""
        with self._lock:
            rules = list(self._rules)
        for rule in rules:
            self._register_rule(rule)

    def _save_state(self) -> None:
        """Persist state and rules to YAML."""
        if not _YAML_AVAILABLE:
            return
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            data = {
                "state": self._state,
                "next_rule_id": self._next_rule_id,
                "saved_at": _now(),
                "rules": [
                    {k: v for k, v in r.items() if not k.startswith("_")}
                    for r in self._rules
                ],
            }
        with open(STATE_FILE, "w") as f:
            yaml.dump(data, f, allow_unicode=True, default_flow_style=False)

    def _load_state(self) -> None:
        """Load persisted state and rules from YAML."""
        if not _YAML_AVAILABLE or not STATE_FILE.exists():
            return
        try:
            with open(STATE_FILE) as f:
                data = yaml.safe_load(f) or {}
            self._next_rule_id = data.get("next_rule_id", 1)
            self._rules = data.get("rules", [])
            # Don't restore running state — always start fresh as idle
        except Exception:
            pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
