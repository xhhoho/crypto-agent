# Test Suite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为 crypto-agent 建立完整的 pytest 测试体系（~130 用例），覆盖 v1–v13 所有模块。

**Architecture:** 三层测试：unit（全 mock）、integration（真实 API）、manual（花钱脚本）。unit 默认跑，integration/manual 按 marker 选择性跑。

**Tech Stack:** pytest, pytest-cov, pytest-timeout, unittest.mock

**Spec:** `docs/superpowers/specs/2026-03-23-crypto-agent-test-architecture-design.md`

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `requirements-dev.txt` | Modify | 补充 pytest-cov, pytest-timeout |
| `pytest.ini` | Create | 测试配置、marker 定义、默认参数 |
| `tests/conftest.py` | Modify | 全局 fixture：mock_config |
| `tests/unit/__init__.py` | Create | 包标记 |
| `tests/unit/conftest.py` | Create | 单元测试 fixture：mock_ccxt、tmp_data_dir、risk_manager |
| `tests/unit/test_config.py` | Create | config.py 单元测试（~8 用例） |
| `tests/unit/test_system_prompt.py` | Create | system_prompt.py 单元测试（~3 用例） |
| `tests/unit/test_persistence.py` | Create | persistence.py 单元测试（~12 用例） |
| `tests/unit/test_exchange_client.py` | Create | exchange_client.py 单元测试（~20 用例） |
| `tests/unit/test_exchange_stream.py` | Create | exchange_stream.py 单元测试（~8 用例） |
| `tests/unit/test_notifier.py` | Create | notifier.py 单元测试（~8 用例） |
| `tests/unit/test_risk_manager.py` | Create | risk_manager.py 单元测试（~18 用例） |
| `tests/unit/test_autonomous.py` | Create | autonomous.py 单元测试（~15 用例） |
| `tests/unit/test_exchange_tools.py` | Create | exchange_tools.py 单元测试（~25 用例） |
| `tests/unit/test_agent.py` | Create | agent.py 单元测试（~5 用例） |
| `tests/integration/__init__.py` | Create | 包标记 |
| `tests/integration/conftest.py` | Create | 集成测试 fixture：live_config、live_spot、live_futures |
| `tests/integration/test_spot.py` | Create | 现货集成测试（~3 用例） |
| `tests/integration/test_futures.py` | Create | 合约集成测试（~3 用例） |
| `tests/integration/test_stream.py` | Create | WebSocket 集成测试（~2 用例） |
| `tests/smoke_test.py` | Modify | 加 @pytest.mark.manual |
| `tests/test_extended.py` | Modify | 加 @pytest.mark.manual |

---

## Task 1: 基础设施

**Files:**
- Modify: `requirements-dev.txt`
- Create: `pytest.ini`
- Modify: `tests/conftest.py`
- Create: `tests/unit/__init__.py`
- Create: `tests/unit/conftest.py`
- Create: `tests/integration/__init__.py`
- Create: `tests/integration/conftest.py`
- Modify: `tests/smoke_test.py`
- Modify: `tests/test_extended.py`

- [ ] **Step 1: 更新 requirements-dev.txt**

```
-r requirements.txt
pytest>=8.0.0
pytest-cov>=5.0.0
pytest-timeout>=2.3.0
```

- [ ] **Step 2: 安装 dev 依赖**

```bash
source .venv/bin/activate
pip install -r requirements-dev.txt
```

- [ ] **Step 3: 创建 pytest.ini**

```ini
[pytest]
testpaths = tests
markers =
    integration: requires real API keys and network
    manual: requires real funds, run explicitly only
addopts = -m "not integration and not manual" -v --tb=short
timeout = 30
```

- [ ] **Step 4: 更新 tests/conftest.py**

```python
"""Global test fixtures."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from config import ExchangeConfig


@pytest.fixture
def mock_config():
    """ExchangeConfig with fake credentials — never hits a real exchange."""
    return ExchangeConfig(
        exchange="kucoin",
        api_key="test_key",
        api_secret="test_secret",
        passphrase="test_pass",
        futures_api_key="test_fkey",
        futures_api_secret="test_fsecret",
        futures_passphrase="test_fpass",
    )
```

- [ ] **Step 5: 创建 tests/unit/__init__.py 和 tests/unit/conftest.py**

`tests/unit/__init__.py` 为空。

`tests/unit/conftest.py`:

```python
"""Unit test fixtures — all external I/O is mocked."""
import pytest
from unittest.mock import MagicMock

# Default risk config YAML for RiskManager tests
DEFAULT_RISK_YAML = """
max_position_pct: 20.0
max_open_orders: 10
max_open_positions: 5
symbol_whitelist: []
min_order_usdt: 1.0
max_session_loss_usdt: 500.0
max_consecutive_losses: 5
emergency_close_enabled: true
"""


@pytest.fixture
def mock_ccxt_exchange():
    """A MagicMock that behaves like a ccxt exchange instance."""
    ex = MagicMock()
    ex.fetch_balance.return_value = {
        "USDT": {"free": 1000.0, "used": 0.0, "total": 1000.0},
        "BTC": {"free": 0.1, "used": 0.0, "total": 0.1},
        "info": {}, "free": {}, "used": {}, "total": {}, "debt": {},
    }
    ex.fetch_ticker.return_value = {
        "bid": 84000.0, "ask": 84100.0, "last": 84050.0,
        "baseVolume": 1234.5, "quoteVolume": 103000000.0,
    }
    ex.create_order.return_value = {
        "id": "order_123", "status": "open", "symbol": "BTC/USDT",
        "side": "buy", "amount": 0.001, "price": 84000.0,
    }
    ex.fetch_order.return_value = {
        "id": "order_123", "status": "closed", "symbol": "BTC/USDT",
        "side": "buy", "amount": 0.001, "filled": 0.001,
        "price": 84000.0, "average": 84050.0,
    }
    ex.cancel_order.return_value = {"id": "order_123", "status": "canceled"}
    ex.fetch_open_orders.return_value = []
    ex.fetch_closed_orders.return_value = []
    ex.fetch_positions.return_value = []
    ex.fetch_my_trades.return_value = []
    ex.fetch_ledger.return_value = []
    return ex


@pytest.fixture
def mock_clients(mock_ccxt_exchange, mock_config):
    """A clients dict with mocked spot/futures ExchangeClient instances."""
    from exchange_client import ExchangeClient
    from unittest.mock import patch

    with patch("exchange_client._make_ccxt_exchange", return_value=mock_ccxt_exchange):
        spot = ExchangeClient("kucoin", "spot", mock_config)
        futures = ExchangeClient("kucoin", "futures", mock_config)

    return {
        "spot": spot,
        "futures": futures,
        "stream": MagicMock(),
        "notifier": MagicMock(),
        "risk": MagicMock(),
        "store": MagicMock(),
        "autonomous": MagicMock(),
    }


@pytest.fixture
def tmp_risk_config(tmp_path):
    """Write a temporary risk_config.yaml and return its path."""
    config = tmp_path / "risk_config.yaml"
    config.write_text(DEFAULT_RISK_YAML)
    return str(config)
```

- [ ] **Step 6: 创建 tests/integration/__init__.py 和 tests/integration/conftest.py**

`tests/integration/__init__.py` 为空。

`tests/integration/conftest.py`:

```python
"""Integration test fixtures — real API, real network."""
import pytest
from config import load_exchange_config
from exchange_client import ExchangeClient
from exchange_stream import ExchangeStream


@pytest.fixture(scope="session")
def live_config():
    try:
        return load_exchange_config("kucoin")
    except EnvironmentError:
        pytest.skip("No API keys configured")


@pytest.fixture(scope="session")
def live_spot(live_config):
    return ExchangeClient("kucoin", "spot", live_config)


@pytest.fixture(scope="session")
def live_futures(live_config):
    return ExchangeClient("kucoin", "futures", live_config)


@pytest.fixture
def live_stream(live_config):
    stream = ExchangeStream("kucoin", live_config)
    stream.start()
    yield stream
    stream.stop()
```

- [ ] **Step 7: 给现有手动测试加 marker**

`tests/smoke_test.py` 顶部加:
```python
import pytest
pytestmark = pytest.mark.manual
```

`tests/test_extended.py` 顶部加:
```python
import pytest
pytestmark = pytest.mark.manual
```

- [ ] **Step 8: 验证框架搭建成功**

```bash
pytest --co -q
# 期望：collected 0 items（还没有 unit 测试）
# 不应报错
```

- [ ] **Step 9: Commit**

```bash
git add pytest.ini requirements-dev.txt tests/
git commit -m "test: infrastructure — pytest.ini, fixtures, markers, directory structure"
```

---

## Task 2: test_config.py（~8 用例）

**Files:**
- Create: `tests/unit/test_config.py`

- [ ] **Step 1: 编写测试**

```python
"""Unit tests for config.py."""
import os
import pytest
from config import ExchangeConfig, load_exchange_config, load_config


class TestExchangeConfig:
    def test_futures_fallback_to_spot(self):
        cfg = ExchangeConfig(exchange="binance", api_key="k", api_secret="s")
        assert cfg.futures_api_key == "k"
        assert cfg.futures_api_secret == "s"

    def test_explicit_futures_not_overridden(self):
        cfg = ExchangeConfig(
            exchange="kucoin", api_key="k", api_secret="s",
            futures_api_key="fk", futures_api_secret="fs",
        )
        assert cfg.futures_api_key == "fk"


class TestLoadExchangeConfig:
    def test_kucoin_requires_passphrase(self, monkeypatch):
        monkeypatch.setenv("KUCOIN_API_KEY", "k")
        monkeypatch.setenv("KUCOIN_API_SECRET", "s")
        monkeypatch.delenv("KUCOIN_PASSPHRASE", raising=False)
        with pytest.raises(EnvironmentError, match="PASSPHRASE"):
            load_exchange_config("kucoin")

    def test_binance_no_passphrase_needed(self, monkeypatch):
        monkeypatch.setenv("BINANCE_API_KEY", "k")
        monkeypatch.setenv("BINANCE_API_SECRET", "s")
        cfg = load_exchange_config("binance")
        assert cfg.exchange == "binance"
        assert cfg.passphrase == ""

    def test_okx_requires_passphrase(self, monkeypatch):
        monkeypatch.setenv("OKX_API_KEY", "k")
        monkeypatch.setenv("OKX_API_SECRET", "s")
        monkeypatch.delenv("OKX_PASSPHRASE", raising=False)
        with pytest.raises(EnvironmentError, match="PASSPHRASE"):
            load_exchange_config("okx")

    def test_missing_api_key_raises(self, monkeypatch):
        monkeypatch.delenv("BINANCE_API_KEY", raising=False)
        with pytest.raises(EnvironmentError, match="API_KEY"):
            load_exchange_config("binance")

    def test_missing_api_secret_raises(self, monkeypatch):
        monkeypatch.setenv("BINANCE_API_KEY", "k")
        monkeypatch.delenv("BINANCE_API_SECRET", raising=False)
        with pytest.raises(EnvironmentError, match="API_SECRET"):
            load_exchange_config("binance")

    def test_kucoin_separate_futures_keys(self, monkeypatch):
        monkeypatch.setenv("KUCOIN_API_KEY", "spot_k")
        monkeypatch.setenv("KUCOIN_API_SECRET", "spot_s")
        monkeypatch.setenv("KUCOIN_PASSPHRASE", "spot_p")
        monkeypatch.setenv("KUCOIN_FUTURES_API_KEY", "fut_k")
        monkeypatch.setenv("KUCOIN_FUTURES_API_SECRET", "fut_s")
        monkeypatch.setenv("KUCOIN_FUTURES_PASSPHRASE", "fut_p")
        cfg = load_exchange_config("kucoin")
        assert cfg.api_key == "spot_k"
        assert cfg.futures_api_key == "fut_k"

    def test_load_config_backward_compat(self, monkeypatch):
        monkeypatch.setenv("KUCOIN_API_KEY", "k")
        monkeypatch.setenv("KUCOIN_API_SECRET", "s")
        monkeypatch.setenv("KUCOIN_PASSPHRASE", "p")
        cfg = load_config()
        assert cfg.exchange == "kucoin"
```

- [ ] **Step 2: 运行测试**

```bash
pytest tests/unit/test_config.py -v
```

- [ ] **Step 3: Commit**

```bash
git add tests/unit/test_config.py
git commit -m "test: config.py — 8 unit tests for env loading and validation"
```

---

## Task 3: test_system_prompt.py（~3 用例）

**Files:**
- Create: `tests/unit/test_system_prompt.py`

- [ ] **Step 1: 编写测试**

```python
"""Unit tests for system_prompt.py."""
from system_prompt import get_system_prompt, SYSTEM_PROMPT


def test_kucoin_prompt_contains_name():
    p = get_system_prompt("kucoin")
    assert "KuCoin" in p


def test_binance_prompt_contains_name():
    assert "Binance" in get_system_prompt("binance")


def test_unknown_exchange_uses_uppercase():
    p = get_system_prompt("mexc")
    assert "MEXC" in p


def test_system_prompt_constant_is_kucoin():
    assert SYSTEM_PROMPT == get_system_prompt("kucoin")
```

- [ ] **Step 2: 运行并 commit**

```bash
pytest tests/unit/test_system_prompt.py -v
git add tests/unit/test_system_prompt.py
git commit -m "test: system_prompt.py — 4 unit tests"
```

---

## Task 4: test_persistence.py（~12 用例）

**Files:**
- Create: `tests/unit/test_persistence.py`

- [ ] **Step 1: 编写测试**

```python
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
```

- [ ] **Step 2: 运行并 commit**

```bash
pytest tests/unit/test_persistence.py -v
git add tests/unit/test_persistence.py
git commit -m "test: persistence.py — 12 unit tests for JSONL/YAML persistence"
```

---

## Task 5: test_exchange_client.py（~20 用例）

**Files:**
- Create: `tests/unit/test_exchange_client.py`

- [ ] **Step 1: 编写测试**

```python
"""Unit tests for exchange_client.py."""
import pytest
from unittest.mock import patch, MagicMock
from exchange_client import ExchangeClient, _make_ccxt_exchange
from config import ExchangeConfig


@pytest.fixture
def cfg():
    return ExchangeConfig(
        exchange="kucoin", api_key="k", api_secret="s", passphrase="p",
        futures_api_key="fk", futures_api_secret="fs", futures_passphrase="fp",
    )


@pytest.fixture
def mock_ex():
    ex = MagicMock()
    ex.fetch_balance.return_value = {
        "USDT": {"free": 1000.0, "used": 0.0, "total": 1000.0},
        "info": {}, "free": {}, "used": {}, "total": {}, "debt": {},
    }
    ex.fetch_ticker.return_value = {
        "bid": 84000.0, "ask": 84100.0, "last": 84050.0,
        "baseVolume": 1234.5, "quoteVolume": 103000000.0,
    }
    ex.create_order.return_value = {
        "id": "o1", "status": "open", "symbol": "BTC/USDT",
        "side": "buy", "amount": 0.001, "price": 84000.0,
    }
    ex.fetch_order.return_value = {
        "id": "o1", "status": "closed", "symbol": "BTC/USDT",
        "side": "buy", "amount": 0.001, "filled": 0.001,
        "price": 84000.0, "average": 84050.0,
    }
    ex.cancel_order.return_value = {}
    ex.fetch_open_orders.return_value = []
    ex.fetch_closed_orders.return_value = []
    ex.fetch_positions.return_value = []
    ex.fetch_my_trades.return_value = []
    ex.fetch_ledger.return_value = []
    return ex


@pytest.fixture
def client(cfg, mock_ex):
    with patch("exchange_client._make_ccxt_exchange", return_value=mock_ex):
        return ExchangeClient("kucoin", "spot", cfg)


@pytest.fixture
def futures_client(cfg, mock_ex):
    with patch("exchange_client._make_ccxt_exchange", return_value=mock_ex):
        return ExchangeClient("kucoin", "futures", cfg)


class TestFactory:
    @pytest.mark.parametrize("exchange", ["kucoin", "binance", "bybit", "okx"])
    @pytest.mark.parametrize("market", ["spot", "futures"])
    def test_supported_exchanges(self, exchange, market, cfg):
        cfg_copy = ExchangeConfig(
            exchange=exchange, api_key="k", api_secret="s", passphrase="p",
        )
        with patch("exchange_client.ccxt") as mock_ccxt:
            mock_ccxt.kucoin.return_value = MagicMock()
            mock_ccxt.kucoinfutures.return_value = MagicMock()
            mock_ccxt.binance.return_value = MagicMock()
            mock_ccxt.bybit.return_value = MagicMock()
            mock_ccxt.okx.return_value = MagicMock()
            ExchangeClient(exchange, market, cfg_copy)  # should not raise

    def test_unsupported_exchange_raises(self, cfg):
        with pytest.raises(ValueError, match="Unsupported exchange"):
            _make_ccxt_exchange("unknown", "spot", cfg)

    def test_invalid_market_raises(self, cfg):
        with patch("exchange_client._make_ccxt_exchange", return_value=MagicMock()):
            with pytest.raises(ValueError, match="market must be"):
                ExchangeClient("kucoin", "invalid", cfg)


class TestBalance:
    def test_filters_metadata_and_zero(self, client, mock_ex):
        result = client.get_balance()
        assert "USDT" in result
        assert "info" not in result

    def test_returns_empty_dict_if_no_assets(self, client, mock_ex):
        mock_ex.fetch_balance.return_value = {
            "info": {}, "free": {}, "used": {}, "total": {}, "debt": {},
        }
        assert client.get_balance() == {}


class TestPlaceOrder:
    def test_market_order_rejects_price(self, client):
        with pytest.raises(ValueError, match="price must be None"):
            client.place_order("BTC/USDT", "buy", "market", 0.001, price=84000)

    def test_limit_order_requires_price(self, client):
        with pytest.raises(ValueError, match="price is required"):
            client.place_order("BTC/USDT", "buy", "limit", 0.001)

    def test_successful_order_returns_dict(self, client, mock_ex):
        result = client.place_order("BTC/USDT", "buy", "limit", 0.001, price=84000)
        assert result["order_id"] == "o1"
        assert result["status"] == "open"


class TestStopOrder:
    def test_stop_market_rejects_price(self, client):
        with pytest.raises(ValueError, match="price must be None"):
            client.place_stop_order("BTC/USDT", "sell", 80000.0, "stop_market", 0.001, price=79000)

    def test_stop_limit_requires_price(self, client):
        with pytest.raises(ValueError, match="price is required"):
            client.place_stop_order("BTC/USDT", "sell", 80000.0, "stop_limit", 0.001)


class TestTpslOrder:
    def test_spot_raises(self, client):
        with pytest.raises(NotImplementedError):
            client.place_tpsl_order("BTC/USDT", "buy", 1)

    def test_no_tp_no_sl_raises(self, futures_client):
        with pytest.raises(ValueError, match="at least one"):
            futures_client.place_tpsl_order("BTC/USDT:USDT", "buy", 1)


class TestFuturesOnly:
    def test_get_positions_spot_raises(self, client):
        with pytest.raises(NotImplementedError):
            client.get_positions()

    def test_set_leverage_spot_raises(self, client):
        with pytest.raises(NotImplementedError):
            client.set_leverage("BTC/USDT", 10)

    def test_set_margin_mode_spot_raises(self, client):
        with pytest.raises(NotImplementedError):
            client.set_margin_mode("BTC/USDT", "cross")

    def test_set_margin_mode_invalid_raises(self, futures_client):
        with pytest.raises(ValueError, match="mode must be"):
            futures_client.set_margin_mode("BTC/USDT:USDT", "invalid")

    def test_get_realized_pnl_spot_raises(self, client):
        with pytest.raises(NotImplementedError):
            client.get_realized_pnl()
```

- [ ] **Step 2: 运行并 commit**

```bash
pytest tests/unit/test_exchange_client.py -v
git add tests/unit/test_exchange_client.py
git commit -m "test: exchange_client.py — 20 unit tests for factory, orders, validation"
```

---

## Task 6: test_exchange_stream.py（~8 用例）

**Files:**
- Create: `tests/unit/test_exchange_stream.py`

- [ ] **Step 1: 编写测试**

```python
"""Unit tests for exchange_stream.py."""
import pytest
from unittest.mock import MagicMock
from exchange_stream import ExchangeStream, PriceAlert


class TestPriceAlert:
    def test_describe_above(self):
        a = PriceAlert(id=1, symbol="BTC/USDT", price=90000.0, direction="above")
        assert "上涨至" in a.describe()
        assert "等待中" in a.describe()

    def test_describe_fired(self):
        a = PriceAlert(id=1, symbol="BTC/USDT", price=90000.0, direction="below", fired=True)
        assert "已触发" in a.describe()


class TestAlertManagement:
    @pytest.fixture
    def stream(self, mock_config):
        # Don't start — just test alert CRUD
        return ExchangeStream("kucoin", mock_config)

    def test_add_and_list(self, stream):
        aid = stream.add_price_alert("BTC/USDT", 80000.0, "below")
        alerts = stream.list_alerts()
        assert len(alerts) == 1
        assert alerts[0].id == aid

    def test_remove(self, stream):
        aid = stream.add_price_alert("BTC/USDT", 80000.0, "below")
        assert stream.remove_alert(aid) is True
        assert stream.list_alerts() == []

    def test_remove_nonexistent(self, stream):
        assert stream.remove_alert(999) is False

    def test_invalid_direction_raises(self, stream):
        with pytest.raises(ValueError, match="direction must be"):
            stream.add_price_alert("BTC/USDT", 80000.0, "sideways")


class TestCheckAlerts:
    @pytest.fixture
    def stream(self, mock_config):
        return ExchangeStream("kucoin", mock_config)

    def test_below_triggers(self, stream):
        stream.add_price_alert("BTC/USDT", 80000.0, "below")
        stream._check_alerts("BTC/USDT", 79000.0)
        assert stream.list_alerts()[0].fired is True

    def test_above_triggers(self, stream):
        stream.add_price_alert("BTC/USDT", 90000.0, "above")
        stream._check_alerts("BTC/USDT", 91000.0)
        assert stream.list_alerts()[0].fired is True

    def test_callback_called(self, stream):
        cb = MagicMock()
        stream.add_price_alert("BTC/USDT", 80000.0, "below", callback=cb)
        stream._check_alerts("BTC/USDT", 79000.0)
        # callback is called in a daemon thread; give it a moment
        import time
        time.sleep(0.1)
        cb.assert_called_once()
```

- [ ] **Step 2: 运行并 commit**

```bash
pytest tests/unit/test_exchange_stream.py -v
git add tests/unit/test_exchange_stream.py
git commit -m "test: exchange_stream.py — 8 unit tests for alerts and triggers"
```

---

## Task 7: test_notifier.py（~8 用例）

**Files:**
- Create: `tests/unit/test_notifier.py`

- [ ] **Step 1: 编写测试**

```python
"""Unit tests for notifier.py."""
import pytest
from unittest.mock import patch, MagicMock
from notifier import Notifier


@pytest.fixture
def tg_notifier(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake_token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")
    monkeypatch.delenv("FEISHU_WEBHOOK_URL", raising=False)
    return Notifier()


@pytest.fixture
def empty_notifier(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.delenv("FEISHU_WEBHOOK_URL", raising=False)
    return Notifier()


class TestConfiguration:
    def test_no_backends(self, empty_notifier):
        assert empty_notifier.is_configured() is False

    def test_telegram_configured(self, tg_notifier):
        assert tg_notifier.is_configured() is True

    def test_status_string(self, tg_notifier):
        s = tg_notifier.status()
        assert "Telegram" in s


class TestSend:
    @patch("notifier.urllib.request.urlopen")
    def test_send_success(self, mock_urlopen, tg_notifier):
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"ok": true}'
        mock_resp.__enter__ = lambda s: mock_resp
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = tg_notifier.send("test message")
        assert result["sent"] > 0

    def test_send_no_backends(self, empty_notifier):
        result = empty_notifier.send("test")
        assert result["sent"] == 0
        assert result["reason"] == "no backends configured"

    @patch("notifier.urllib.request.urlopen")
    def test_rate_limiting(self, mock_urlopen, tg_notifier):
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"ok": true}'
        mock_resp.__enter__ = lambda s: mock_resp
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        # Send 10 messages (should succeed)
        for _ in range(10):
            tg_notifier.send("msg")

        # 11th should be rate limited
        result = tg_notifier.send("one too many")
        assert result["reason"] == "rate limited"

    @patch("notifier.urllib.request.urlopen")
    def test_network_error_handled(self, mock_urlopen, tg_notifier):
        import urllib.error
        mock_urlopen.side_effect = urllib.error.URLError("connection refused")
        result = tg_notifier.send("test")
        assert result["sent"] == 0
```

- [ ] **Step 2: 运行并 commit**

```bash
pytest tests/unit/test_notifier.py -v
git add tests/unit/test_notifier.py
git commit -m "test: notifier.py — 8 unit tests for send, rate limiting, error handling"
```

---

## Task 8: test_risk_manager.py（~18 用例）

**Files:**
- Create: `tests/unit/test_risk_manager.py`

- [ ] **Step 1: 编写测试**

```python
"""Unit tests for risk_manager.py."""
import pytest
from unittest.mock import MagicMock
from risk_manager import RiskManager, RiskViolationError, CircuitBreakerError


@pytest.fixture
def rm(tmp_risk_config):
    return RiskManager(config_path=tmp_risk_config)


@pytest.fixture
def clients():
    spot = MagicMock()
    spot.get_balance.return_value = {"USDT": {"free": 1000, "used": 0, "total": 1000}}
    spot.list_open_orders.return_value = []
    futures = MagicMock()
    futures.list_open_orders.return_value = []
    futures.get_positions.return_value = []
    return {"spot": spot, "futures": futures}


class TestCircuitBreaker:
    def test_not_tripped_initially(self, rm):
        assert rm.get_status()["circuit_broken"] is False

    def test_session_loss_trips(self, rm):
        rm.record_trade_result(-500.0)
        assert rm.get_status()["circuit_broken"] is True
        assert "亏损" in rm.get_status()["circuit_reason"]

    def test_consecutive_losses_trips(self, rm):
        for _ in range(5):
            rm.record_trade_result(-10.0)
        assert rm.get_status()["circuit_broken"] is True
        assert "连续" in rm.get_status()["circuit_reason"]

    def test_win_resets_consecutive(self, rm):
        rm.record_trade_result(-10.0)
        rm.record_trade_result(-10.0)
        rm.record_trade_result(50.0)  # win
        assert rm.get_status()["consecutive_losses"] == 0

    def test_resume_clears_circuit(self, rm):
        rm.record_trade_result(-500.0)
        rm.resume()
        assert rm.get_status()["circuit_broken"] is False

    def test_check_order_blocked_when_tripped(self, rm, clients):
        rm.record_trade_result(-500.0)
        with pytest.raises(CircuitBreakerError):
            rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.001, 84000, clients)


class TestCheckOrder:
    def test_passes_valid_order(self, rm, clients):
        rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.001, 84000.0, clients)

    def test_symbol_whitelist_blocks(self, rm, clients, tmp_risk_config):
        import pathlib
        pathlib.Path(tmp_risk_config).write_text("""
symbol_whitelist:
  - ETH/USDT
""")
        rm._config_mtime = 0  # force reload
        with pytest.raises(RiskViolationError, match="白名单"):
            rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.001, 84000.0, clients)

    def test_min_order_usdt_blocks(self, rm, clients):
        with pytest.raises(RiskViolationError, match="低于最小"):
            rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.00001, 0.5, clients)

    def test_max_position_pct_blocks(self, rm, clients):
        # 1000 USDT total, 20% max = 200 USDT max
        with pytest.raises(RiskViolationError, match="超过上限"):
            rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.5, 84000.0, clients)

    def test_max_open_orders_blocks(self, rm, clients):
        clients["spot"].list_open_orders.return_value = [{}] * 10
        with pytest.raises(RiskViolationError, match="挂单数"):
            rm.check_order("spot", "BTC/USDT", "buy", "limit", 0.001, 84000.0, clients)

    def test_max_positions_blocks(self, rm, clients):
        clients["futures"].get_positions.return_value = [{}] * 5
        with pytest.raises(RiskViolationError, match="持仓数"):
            rm.check_order("futures", "BTC/USDT:USDT", "buy", "limit", 0.001, 84000.0, clients)

    def test_market_order_skips_price_checks(self, rm, clients):
        # price=None should not trigger min_order_usdt or max_position_pct
        rm.check_order("spot", "BTC/USDT", "buy", "market", 0.001, None, clients)

    def test_sell_skips_position_pct_check(self, rm, clients):
        # Sell should not trigger max_position_pct even with high amount
        rm.check_order("spot", "BTC/USDT", "sell", "limit", 100, 84000.0, clients)


class TestEmergencyCloseAll:
    def test_cancels_orders_and_closes_positions(self, rm, clients):
        clients["spot"].list_open_orders.return_value = [
            {"order_id": "o1", "symbol": "BTC/USDT"},
        ]
        clients["futures"].list_open_orders.return_value = []
        clients["futures"].get_positions.return_value = [
            {"symbol": "BTC/USDT:USDT", "side": "long", "contracts": 1},
        ]
        actions = rm.emergency_close_all(clients)
        assert len(actions) == 2
        clients["spot"].cancel_order.assert_called_once()
        clients["futures"].place_order.assert_called_once()

    def test_disabled_returns_message(self, rm, clients, tmp_risk_config):
        import pathlib
        pathlib.Path(tmp_risk_config).write_text("emergency_close_enabled: false")
        rm._config_mtime = 0
        actions = rm.emergency_close_all(clients)
        assert "禁用" in actions[0]


class TestHotReload:
    def test_config_changes_take_effect(self, rm, tmp_risk_config):
        import pathlib
        pathlib.Path(tmp_risk_config).write_text("max_consecutive_losses: 2")
        rm._config_mtime = 0
        rm.record_trade_result(-1.0)
        rm.record_trade_result(-1.0)
        assert rm.get_status()["circuit_broken"] is True

    def test_missing_config_uses_defaults(self, tmp_path):
        rm = RiskManager(config_path=str(tmp_path / "nonexistent.yaml"))
        status = rm.get_status()
        assert status["max_session_loss_usdt"] == 500.0
```

- [ ] **Step 2: 运行并 commit**

```bash
pytest tests/unit/test_risk_manager.py -v
git add tests/unit/test_risk_manager.py
git commit -m "test: risk_manager.py — 18 unit tests for circuit breaker, validation, emergency close"
```

---

## Task 9: test_autonomous.py（~15 用例）

**Files:**
- Create: `tests/unit/test_autonomous.py`

- [ ] **Step 1: 编写测试**

```python
"""Unit tests for autonomous.py."""
import pytest
from unittest.mock import MagicMock, patch
from autonomous import AutonomousAgent


@pytest.fixture
def mock_agent():
    agent = MagicMock()
    agent._execute_with_risk.return_value = "ok"
    return agent


@pytest.fixture
def auto(mock_agent, tmp_path):
    clients = {
        "stream": MagicMock(),
        "notifier": MagicMock(),
        "risk": MagicMock(),
        "store": MagicMock(),
        "spot": MagicMock(),
        "futures": MagicMock(),
    }
    clients["risk"].get_status.return_value = {"circuit_broken": False}
    with patch("autonomous.Path", return_value=tmp_path / "agent_state.yaml"):
        a = AutonomousAgent(mock_agent, clients)
    # Override state file to use tmp_path
    a._state_file = tmp_path / "agent_state.yaml"
    return a


class TestRuleManagement:
    def test_add_rule_returns_id(self, auto):
        rid = auto.add_rule({
            "name": "test", "trigger": "time",
            "interval_seconds": 60, "action": "get_ticker",
            "params": {"market": "spot", "symbol": "BTC/USDT"},
        })
        assert isinstance(rid, int)

    def test_list_rules(self, auto):
        auto.add_rule({
            "name": "r1", "trigger": "time",
            "interval_seconds": 60, "action": "get_ticker",
            "params": {},
        })
        rules = auto.list_rules()
        assert len(rules) == 1
        assert rules[0]["name"] == "r1"

    def test_remove_rule(self, auto):
        rid = auto.add_rule({
            "name": "r1", "trigger": "time",
            "interval_seconds": 60, "action": "get_ticker",
            "params": {},
        })
        assert auto.remove_rule(rid) is True
        assert auto.list_rules() == []

    def test_remove_nonexistent(self, auto):
        assert auto.remove_rule(999) is False


class TestStateMachine:
    def test_initial_state_idle(self, auto):
        assert auto.get_status()["state"] == "idle"

    def test_start_sets_monitoring(self, auto):
        auto.start()
        assert auto.get_status()["state"] == "monitoring"
        auto.stop()

    def test_pause_sets_paused(self, auto):
        auto.start()
        auto.pause()
        assert auto.get_status()["state"] == "paused"
        auto.stop()

    def test_stop_sets_idle(self, auto):
        auto.start()
        auto.stop()
        assert auto.get_status()["state"] == "idle"


class TestFireRule:
    def test_fire_calls_agent(self, auto, mock_agent):
        auto.start()
        rule = {
            "name": "test", "trigger": "time", "action": "get_ticker",
            "params": {"market": "spot", "symbol": "BTC/USDT"},
            "enabled": True, "fire_count": 0,
        }
        auto.fire_rule(rule)
        mock_agent._execute_with_risk.assert_called_once()
        auto.stop()

    def test_fire_skipped_when_paused(self, auto, mock_agent):
        auto.start()
        auto.pause()
        rule = {
            "name": "test", "trigger": "time", "action": "get_ticker",
            "params": {}, "enabled": True, "fire_count": 0,
        }
        auto.fire_rule(rule)
        mock_agent._execute_with_risk.assert_not_called()
        auto.stop()

    def test_fire_increments_count(self, auto, mock_agent):
        auto.start()
        rule = {
            "name": "test", "trigger": "time", "action": "get_ticker",
            "params": {}, "enabled": True, "fire_count": 0,
        }
        auto.fire_rule(rule)
        assert rule["fire_count"] == 1
        auto.stop()


class TestPersistence:
    def test_state_saved_on_add_rule(self, auto):
        auto.add_rule({
            "name": "r1", "trigger": "time",
            "interval_seconds": 60, "action": "get_ticker",
            "params": {},
        })
        assert auto._state_file.exists()

    def test_get_status_returns_rule_count(self, auto):
        auto.add_rule({"name": "r1", "trigger": "time", "interval_seconds": 60, "action": "a", "params": {}})
        auto.add_rule({"name": "r2", "trigger": "time", "interval_seconds": 120, "action": "b", "params": {}})
        assert auto.get_status()["rule_count"] == 2
```

- [ ] **Step 2: 运行并 commit**

```bash
pytest tests/unit/test_autonomous.py -v
git add tests/unit/test_autonomous.py
git commit -m "test: autonomous.py — 15 unit tests for rules, state machine, fire logic"
```

---

## Task 10: test_exchange_tools.py（~25 用例）

**Files:**
- Create: `tests/unit/test_exchange_tools.py`

- [ ] **Step 1: 编写测试**

```python
"""Unit tests for tools/exchange_tools.py."""
import pytest
from unittest.mock import MagicMock
from tools.exchange_tools import execute_tool, TOOL_SCHEMAS, TOOL_HANDLERS


class TestToolRegistry:
    def test_schema_count(self):
        assert len(TOOL_SCHEMAS) == 34

    def test_handler_count(self):
        assert len(TOOL_HANDLERS) == 34

    def test_schemas_and_handlers_match(self):
        schema_names = {s["name"] for s in TOOL_SCHEMAS}
        handler_names = set(TOOL_HANDLERS.keys())
        assert schema_names == handler_names

    def test_unknown_tool(self):
        result = execute_tool("nonexistent_tool", {}, {})
        assert "未知工具" in result


class TestBalanceHandler:
    def test_success(self, mock_clients):
        result = execute_tool("get_balance", {"market": "spot"}, mock_clients)
        assert "USDT" in result

    def test_empty_balance(self, mock_clients):
        mock_clients["spot"]._exchange.fetch_balance.return_value = {
            "info": {}, "free": {}, "used": {}, "total": {}, "debt": {},
        }
        result = execute_tool("get_balance", {"market": "spot"}, mock_clients)
        assert "暂无资产" in result


class TestTickerHandler:
    def test_success(self, mock_clients):
        result = execute_tool(
            "get_ticker",
            {"market": "spot", "symbol": "BTC/USDT"},
            mock_clients,
        )
        assert "84050" in result or "最新价" in result


class TestPlaceOrderHandler:
    def test_success(self, mock_clients):
        result = execute_tool(
            "place_order",
            {"market": "spot", "symbol": "BTC/USDT", "side": "buy",
             "order_type": "limit", "amount": 0.001, "price": 84000},
            mock_clients,
        )
        assert "下单成功" in result

    def test_insufficient_funds(self, mock_clients):
        import ccxt
        mock_clients["spot"]._exchange.create_order.side_effect = ccxt.InsufficientFunds()
        result = execute_tool(
            "place_order",
            {"market": "spot", "symbol": "BTC/USDT", "side": "buy",
             "order_type": "market", "amount": 999},
            mock_clients,
        )
        assert "余额不足" in result


class TestCancelOrderHandler:
    def test_success(self, mock_clients):
        result = execute_tool(
            "cancel_order",
            {"market": "spot", "order_id": "o1", "symbol": "BTC/USDT"},
            mock_clients,
        )
        assert "撤单成功" in result

    def test_order_not_found(self, mock_clients):
        import ccxt
        mock_clients["spot"]._exchange.cancel_order.side_effect = ccxt.OrderNotFound()
        result = execute_tool(
            "cancel_order",
            {"market": "spot", "order_id": "bad", "symbol": "BTC/USDT"},
            mock_clients,
        )
        assert "不存在" in result


class TestRiskHandlers:
    def test_get_risk_status(self, mock_clients):
        mock_clients["risk"].get_status.return_value = {
            "circuit_broken": False, "circuit_reason": "",
            "session_loss_usdt": 0, "consecutive_losses": 0,
            "max_session_loss_usdt": 500, "max_consecutive_losses": 5,
            "max_position_pct": 20, "symbol_whitelist": [],
        }
        result = execute_tool("get_risk_status", {}, mock_clients)
        assert "正常" in result

    def test_resume_trading(self, mock_clients):
        result = execute_tool("resume_trading", {}, mock_clients)
        assert "恢复" in result

    def test_record_trade_result(self, mock_clients):
        mock_clients["risk"].get_status.return_value = {
            "circuit_broken": False, "session_loss_usdt": 50.0,
            "consecutive_losses": 1,
        }
        result = execute_tool("record_trade_result", {"pnl": -50.0}, mock_clients)
        assert "已记录" in result

    def test_risk_not_initialized(self):
        result = execute_tool("get_risk_status", {}, {})
        assert "未初始化" in result


class TestAutonomousHandlers:
    def test_start(self, mock_clients):
        result = execute_tool("start_autonomous", {}, mock_clients)
        assert "启动" in result

    def test_stop(self, mock_clients):
        result = execute_tool("stop_autonomous", {}, mock_clients)
        assert "停止" in result

    def test_not_initialized(self):
        result = execute_tool("start_autonomous", {}, {})
        assert "未初始化" in result


class TestNotificationHandlers:
    def test_send(self, mock_clients):
        mock_clients["notifier"].send.return_value = {"sent": 1}
        result = execute_tool("send_notification", {"message": "test"}, mock_clients)
        assert "已发送" in result

    def test_no_backends(self, mock_clients):
        mock_clients["notifier"].send.return_value = {"sent": 0, "reason": "no backends configured"}
        result = execute_tool("send_notification", {"message": "test"}, mock_clients)
        assert "未配置" in result


class TestPersistenceHandlers:
    def test_get_memory_empty(self, mock_clients):
        mock_clients["store"].get_memory.return_value = {}
        result = execute_tool("get_memory", {}, mock_clients)
        assert "为空" in result

    def test_set_memory(self, mock_clients):
        result = execute_tool("set_memory", {"key": "k", "value": "v"}, mock_clients)
        assert "已记住" in result


class TestPriceAlertHandlers:
    def test_set_alert(self, mock_clients):
        mock_clients["stream"].add_price_alert.return_value = 1
        result = execute_tool(
            "set_price_alert",
            {"symbol": "BTC/USDT", "price": 80000, "direction": "below"},
            mock_clients,
        )
        assert "已设置" in result

    def test_list_alerts_empty(self, mock_clients):
        mock_clients["stream"].list_alerts.return_value = []
        result = execute_tool("list_price_alerts", {}, mock_clients)
        assert "无" in result
```

- [ ] **Step 2: 运行并 commit**

```bash
pytest tests/unit/test_exchange_tools.py -v
git add tests/unit/test_exchange_tools.py
git commit -m "test: exchange_tools.py — 25 unit tests for handlers, errors, dispatch"
```

---

## Task 11: test_agent.py（~5 用例）

**Files:**
- Create: `tests/unit/test_agent.py`

- [ ] **Step 1: 编写测试**

```python
"""Unit tests for agent.py."""
import pytest
from unittest.mock import patch, MagicMock
from agent import TradingAgent
from risk_manager import RiskViolationError


@pytest.fixture
def agent(mock_config):
    with patch("agent.ExchangeClient"), \
         patch("agent.ExchangeStream"), \
         patch("agent.Notifier"), \
         patch("agent.RiskManager") as MockRisk, \
         patch("agent.PersistenceStore"), \
         patch("agent.AutonomousAgent"), \
         patch("agent.anthropic.Anthropic"):
        MockRisk.return_value.check_order = MagicMock()
        a = TradingAgent(mock_config, "kucoin")
    return a


class TestExecuteWithRisk:
    def test_order_tools_call_risk_check(self, agent):
        agent._risk.check_order = MagicMock()
        with patch("agent.execute_tool", return_value="下单成功"):
            agent._execute_with_risk("place_order", {
                "market": "spot", "symbol": "BTC/USDT",
                "side": "buy", "order_type": "market", "amount": 0.001,
            })
        agent._risk.check_order.assert_called_once()

    def test_non_order_tools_skip_risk(self, agent):
        agent._risk.check_order = MagicMock()
        with patch("agent.execute_tool", return_value="ok"):
            agent._execute_with_risk("get_balance", {"market": "spot"})
        agent._risk.check_order.assert_not_called()

    def test_risk_violation_returns_error(self, agent):
        agent._risk.check_order.side_effect = RiskViolationError("blocked")
        result = agent._execute_with_risk("place_order", {
            "market": "spot", "symbol": "BTC/USDT",
            "side": "buy", "order_type": "market", "amount": 0.001,
        })
        assert "风控拦截" in result

    def test_successful_order_logged(self, agent):
        with patch("agent.execute_tool", return_value="下单成功"):
            agent._execute_with_risk("place_order", {
                "market": "spot", "symbol": "BTC/USDT",
                "side": "buy", "order_type": "market", "amount": 0.001,
            })
        agent._store.log_trade.assert_called_once()


class TestReset:
    def test_clears_messages(self, agent):
        agent._messages.append({"role": "user", "content": "test"})
        agent.reset()
        assert agent._messages == []
```

- [ ] **Step 2: 运行并 commit**

```bash
pytest tests/unit/test_agent.py -v
git add tests/unit/test_agent.py
git commit -m "test: agent.py — 5 unit tests for risk intercept, logging, reset"
```

---

## Task 12: 集成测试

**Files:**
- Create: `tests/integration/test_spot.py`
- Create: `tests/integration/test_futures.py`
- Create: `tests/integration/test_stream.py`

- [ ] **Step 1: test_spot.py**

```python
"""Integration tests for spot trading — read-only + safe limit order."""
import pytest


@pytest.mark.integration
class TestSpotIntegration:
    def test_balance(self, live_spot):
        balance = live_spot.get_balance()
        assert isinstance(balance, dict)

    def test_ticker(self, live_spot):
        ticker = live_spot.get_ticker("BTC/USDT")
        assert ticker["last"] > 0
        assert ticker["bid"] > 0

    def test_place_and_cancel(self, live_spot):
        ticker = live_spot.get_ticker("BTC/USDT")
        price = round(ticker["last"] * 0.5, 2)
        order = live_spot.place_order("BTC/USDT", "buy", "limit", 0.0001, price=price)
        assert order["order_id"]
        result = live_spot.cancel_order(order["order_id"], "BTC/USDT")
        assert result["status"] == "canceled"
```

- [ ] **Step 2: test_futures.py**

```python
"""Integration tests for futures — read-only."""
import pytest


@pytest.mark.integration
class TestFuturesIntegration:
    def test_balance(self, live_futures):
        balance = live_futures.get_balance()
        assert isinstance(balance, dict)

    def test_ticker(self, live_futures):
        ticker = live_futures.get_ticker("BTC/USDT:USDT")
        assert ticker["last"] > 0

    def test_positions(self, live_futures):
        positions = live_futures.get_positions()
        assert isinstance(positions, list)
```

- [ ] **Step 3: test_stream.py**

```python
"""Integration tests for WebSocket stream."""
import time
import pytest


@pytest.mark.integration
@pytest.mark.timeout(15)
class TestStreamIntegration:
    def test_receives_price(self, live_stream):
        # Wait up to 10 seconds for a price update
        for _ in range(20):
            price = live_stream.get_latest_price("BTC/USDT")
            if price is not None:
                assert price > 0
                return
            time.sleep(0.5)
        # Subscribe first then wait
        live_stream.add_price_alert("BTC/USDT", 1.0, "above")
        for _ in range(20):
            price = live_stream.get_latest_price("BTC/USDT")
            if price is not None:
                assert price > 0
                return
            time.sleep(0.5)
        pytest.fail("No price received within timeout")
```

- [ ] **Step 4: Commit**

```bash
git add tests/integration/
git commit -m "test: integration tests — spot, futures, stream (real API, zero cost)"
```

---

## Task 13: 最终验证

- [ ] **Step 1: 跑全量 unit 测试**

```bash
pytest tests/unit/ -v --tb=short
# 期望：~122 passed
```

- [ ] **Step 2: 跑覆盖率**

```bash
pytest tests/unit/ --cov=. --cov-report=term-missing
# 期望：整体 ≥80%
```

- [ ] **Step 3: 确认 integration 默认不跑**

```bash
pytest --co -q
# 期望：只收集 unit 测试，不含 integration 和 manual
```

- [ ] **Step 4: Commit（如有修复）**

---

## Success Criteria

- [ ] `pytest` 默认只跑 unit，全部 PASS
- [ ] `pytest -m integration` 跑集成（有 key 时 PASS，无 key 时 skip）
- [ ] `pytest -m manual` 跑手动测试（不影响前两层）
- [ ] 整体覆盖率 ≥80%
- [ ] 无任何 warning 或 deprecated usage
