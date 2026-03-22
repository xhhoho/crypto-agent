"""Persistence — file-based storage for conversations, trades, and agent memory.

Directory layout (all under data/):
    data/
    ├── conversations/
    │   └── YYYY-MM-DD.jsonl     ← one file per day, append-only
    ├── trades.jsonl             ← all executed trades, append-only
    ├── balance_snapshots.jsonl  ← balance snapshots, append-only
    └── memory.yaml              ← agent preferences and learned facts (R/W)

All JSONL files are append-only. Each line is a valid JSON object with a
"timestamp" field. Human-readable, git-trackable, crash-safe.

Usage:
    store = PersistenceStore()
    store.log_message("user", "帮我看看 BTC 价格")
    store.log_message("assistant", "BTC 当前 84,230 USDT")
    store.log_trade({"symbol": "BTC/USDT", "side": "buy", ...})
    store.log_balance({"USDT": {"free": 1000, ...}})

    mem = store.get_memory()
    store.set_memory("preferred_symbols", ["BTC/USDT", "ETH/USDT"])
    summary = store.get_recent_summary(days=7)
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import yaml
    _YAML_AVAILABLE = True
except ImportError:
    _YAML_AVAILABLE = False

DATA_DIR = Path("data")


class PersistenceStore:
    """File-based persistence for the trading agent.

    All writes are append-only JSONL (conversations, trades, balance).
    Memory is a YAML file that supports arbitrary key-value storage.
    """

    def __init__(self, data_dir: str | Path = DATA_DIR) -> None:
        self._root = Path(data_dir)
        self._conv_dir = self._root / "conversations"
        self._trades_file = self._root / "trades.jsonl"
        self._balance_file = self._root / "balance_snapshots.jsonl"
        self._memory_file = self._root / "memory.yaml"
        self._session_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        self._ensure_dirs()

    # ── Conversation logging ──────────────────────────────────────────────────

    def log_message(self, role: str, content: str) -> None:
        """Append a conversation message to today's JSONL file.

        Args:
            role:    "user" | "assistant" | "system"
            content: Message text
        """
        record = {
            "timestamp": _now(),
            "session_id": self._session_id,
            "role": role,
            "content": content,
        }
        self._append(self._today_conv_file(), record)

    def get_recent_messages(self, days: int = 1, limit: int = 50) -> list[dict]:
        """Return recent conversation messages across the last N days."""
        records = []
        for path in sorted(self._conv_dir.glob("*.jsonl"), reverse=True)[:days]:
            records.extend(_read_jsonl(path))
        return records[-limit:]

    # ── Trade logging ─────────────────────────────────────────────────────────

    def log_trade(self, trade: dict) -> None:
        """Append a trade record.

        Args:
            trade: Dict from place_order() result, plus any extra fields.
                   A "timestamp" field is added automatically.
        """
        record = {"timestamp": _now(), **trade}
        self._append(self._trades_file, record)

    def get_trades(self, limit: int = 50) -> list[dict]:
        """Return the most recent N trades."""
        return _read_jsonl(self._trades_file)[-limit:]

    def get_trade_summary(self, days: int = 7) -> dict:
        """Summarise trades over the last N days.

        Returns:
            dict: {total, buys, sells, symbols, total_fees}
        """
        cutoff = _days_ago_ts(days)
        trades = [
            t for t in _read_jsonl(self._trades_file)
            if t.get("timestamp", "") >= cutoff
        ]
        buys = [t for t in trades if t.get("side") == "buy"]
        sells = [t for t in trades if t.get("side") == "sell"]
        symbols = list({t.get("symbol") for t in trades if t.get("symbol")})
        return {
            "total": len(trades),
            "buys": len(buys),
            "sells": len(sells),
            "symbols": symbols,
            "days": days,
        }

    # ── Balance snapshots ─────────────────────────────────────────────────────

    def log_balance(self, balance: dict, market: str = "spot") -> None:
        """Append a balance snapshot."""
        record = {"timestamp": _now(), "market": market, "balance": balance}
        self._append(self._balance_file, record)

    def get_last_balance(self, market: str = "spot") -> dict | None:
        """Return the most recent balance snapshot for a market."""
        records = [
            r for r in _read_jsonl(self._balance_file)
            if r.get("market") == market
        ]
        return records[-1]["balance"] if records else None

    # ── Agent memory ──────────────────────────────────────────────────────────

    def get_memory(self) -> dict:
        """Load the full memory dict from memory.yaml."""
        if not self._memory_file.exists():
            return {}
        if not _YAML_AVAILABLE:
            return {}
        try:
            with open(self._memory_file) as f:
                return yaml.safe_load(f) or {}
        except Exception:
            return {}

    def set_memory(self, key: str, value: Any) -> None:
        """Set a memory key. Creates or updates memory.yaml."""
        mem = self.get_memory()
        mem[key] = value
        self._write_memory(mem)

    def delete_memory(self, key: str) -> bool:
        """Delete a memory key. Returns True if it existed."""
        mem = self.get_memory()
        if key not in mem:
            return False
        del mem[key]
        self._write_memory(mem)
        return True

    def _write_memory(self, mem: dict) -> None:
        if not _YAML_AVAILABLE:
            return
        self._memory_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self._memory_file, "w") as f:
            yaml.dump(mem, f, allow_unicode=True, default_flow_style=False)

    # ── Internals ─────────────────────────────────────────────────────────────

    def _ensure_dirs(self) -> None:
        self._conv_dir.mkdir(parents=True, exist_ok=True)
        self._root.mkdir(parents=True, exist_ok=True)

    def _today_conv_file(self) -> Path:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return self._conv_dir / f"{today}.jsonl"

    def _append(self, path: Path, record: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _days_ago_ts(days: int) -> str:
    from datetime import timedelta
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    records = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return records
