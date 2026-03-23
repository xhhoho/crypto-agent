"""Unit tests for persistence.py."""
import json
import pytest
from persistence import PersistenceStore


@pytest.fixture
def store(tmp_path):
    return PersistenceStore(data_dir=tmp_path / "data")


class TestLogMessage:
    def test_creates_jsonl_file(self, store):
        store.log_message("user", "hello")
        conv_dir = store._root / "conversations"
        files = list(conv_dir.glob("*.jsonl"))
        assert len(files) == 1

    def test_message_format(self, store):
        store.log_message("user", "hello")
        conv_dir = store._root / "conversations"
        content = list(conv_dir.glob("*.jsonl"))[0].read_text().strip()
        record = json.loads(content)
        assert record["role"] == "user"
        assert record["content"] == "hello"
        assert "timestamp" in record


class TestGetRecentMessages:
    def test_returns_messages(self, store):
        store.log_message("user", "msg1")
        store.log_message("assistant", "msg2")
        msgs = store.get_recent_messages(days=1, limit=10)
        assert len(msgs) == 2

    def test_limit_works(self, store):
        for i in range(10):
            store.log_message("user", f"msg{i}")
        msgs = store.get_recent_messages(days=1, limit=3)
        assert len(msgs) == 3


class TestTrades:
    def test_log_and_get_trades(self, store):
        store.log_trade({"symbol": "BTC/USDT", "side": "buy", "amount": 0.1})
        trades = store.get_trades(limit=10)
        assert len(trades) == 1
        assert trades[0]["symbol"] == "BTC/USDT"

    def test_trade_summary(self, store):
        store.log_trade({"symbol": "BTC/USDT", "side": "buy"})
        store.log_trade({"symbol": "ETH/USDT", "side": "sell"})
        s = store.get_trade_summary(days=7)
        assert s["total"] == 2
        assert s["buys"] == 1
        assert s["sells"] == 1
        assert "BTC/USDT" in s["symbols"]


class TestMemory:
    def test_set_and_get(self, store):
        store.set_memory("key1", "value1")
        mem = store.get_memory()
        assert mem["key1"] == "value1"

    def test_overwrite(self, store):
        store.set_memory("k", "v1")
        store.set_memory("k", "v2")
        assert store.get_memory()["k"] == "v2"

    def test_delete(self, store):
        store.set_memory("k", "v")
        store.delete_memory("k")
        assert "k" not in store.get_memory()

    def test_empty_memory(self, store):
        assert store.get_memory() == {}


class TestDirectoryCreation:
    def test_auto_creates_dirs(self, tmp_path):
        data_dir = tmp_path / "nonexistent" / "data"
        store = PersistenceStore(data_dir=data_dir)
        store.log_message("user", "test")
        assert data_dir.exists()
