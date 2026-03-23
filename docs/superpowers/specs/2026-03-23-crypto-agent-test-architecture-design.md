# Design: Crypto Trading Agent — Test Architecture

**Date:** 2026-03-23
**Status:** APPROVED
**Topic:** 全面测试体系设计 — 单元测试 + 集成测试 + 手动测试

---

## 目标

为 crypto-agent 项目建立专业化的测试体系，覆盖 v1–v13 的所有模块（3110 行代码、11 个模块、34 个工具）。当前仅有 2 个手动脚本（v1/v2 时期），v3–v13 零测试覆盖。

---

## 测试分层

```
┌──────────────────────────────────────────┐
│  Manual（手动测试）                       │
│  花真实资金，人工触发                     │
│  pytest -m manual                        │
├──────────────────────────────────────────┤
│  Integration（集成测试）                  │
│  真实 API，零成本操作                     │
│  pytest -m integration                   │
├──────────────────────────────────────────┤
│  Unit（单元测试）                        │
│  全 mock，秒级完成，CI 必跑              │
│  pytest（默认）                          │
└──────────────────────────────────────────┘
```

| 层 | Mock 范围 | 目的 | CI | 预算 |
|----|----------|------|----|------|
| Unit | ccxt、anthropic、urllib、文件 I/O、APScheduler 全 mock | 验证业务逻辑正确 | 必跑 | 0 |
| Integration | 无 mock，打真实交易所 API | 验证 ccxt 调用和交易所兼容性 | 跳过 | 0 USDT |
| Manual | 无 mock，真实交易 | 人工确认关键路径 | 不跑 | ~5 USDT |

---

## 目录结构

```
tests/
├── conftest.py                  ← 全局 fixture（mock_config 等）
├── unit/                        ← 单元测试
│   ├── conftest.py              ← mock_ccxt、tmp_data_dir 等
│   ├── test_config.py
│   ├── test_exchange_client.py
│   ├── test_exchange_stream.py
│   ├── test_risk_manager.py
│   ├── test_persistence.py
│   ├── test_notifier.py
│   ├── test_autonomous.py
│   ├── test_system_prompt.py
│   ├── test_exchange_tools.py
│   └── test_agent.py
├── integration/                 ← 集成测试（需要 .env）
│   ├── conftest.py              ← live_config、live_spot、live_futures
│   ├── test_spot.py
│   ├── test_futures.py
│   └── test_stream.py
├── smoke_test.py                ← 保留，标记 @pytest.mark.manual
└── test_extended.py             ← 保留，标记 @pytest.mark.manual
```

---

## Mock 策略

**原则：只 mock 边界，不 mock 被测模块本身。**

```
被测代码  ←→  Mock 边界
                ├── ccxt.Exchange          (REST API 调用)
                ├── ccxt.pro.Exchange      (WebSocket 连接)
                ├── anthropic.Anthropic    (Claude API)
                ├── urllib.request.urlopen  (Telegram / 飞书)
                ├── 文件系统               (JSONL / YAML 读写)
                ├── APScheduler            (BackgroundScheduler)
                └── threading.Thread       (daemon threads)
```

---

## 核心 Fixture

### 全局（tests/conftest.py）

```python
@pytest.fixture
def mock_config():
    """不连真实交易所的 ExchangeConfig"""
    return ExchangeConfig(
        exchange="kucoin",
        api_key="test_key", api_secret="test_secret",
        passphrase="test_pass",
        futures_api_key="test_fkey", futures_api_secret="test_fsecret",
        futures_passphrase="test_fpass",
    )
```

### 单元测试（tests/unit/conftest.py）

```python
@pytest.fixture
def mock_ccxt(monkeypatch):
    """用 MagicMock 替换 ccxt exchange 实例"""
    mock_exchange = MagicMock()
    mock_exchange.fetch_balance.return_value = {
        "USDT": {"free": 1000.0, "used": 0.0, "total": 1000.0},
        "info": {}, "free": {}, "used": {}, "total": {}, "debt": {},
    }
    mock_exchange.fetch_ticker.return_value = {
        "bid": 84000.0, "ask": 84100.0, "last": 84050.0,
        "baseVolume": 1234.5, "quoteVolume": 103000000.0,
    }
    monkeypatch.setattr("exchange_client.ccxt.kucoin", lambda cfg: mock_exchange)
    monkeypatch.setattr("exchange_client.ccxt.kucoinfutures", lambda cfg: mock_exchange)
    return mock_exchange

@pytest.fixture
def tmp_data_dir(tmp_path):
    """给 PersistenceStore 提供临时目录，测试结束自动清理"""
    return tmp_path / "data"

@pytest.fixture
def risk_manager(tmp_path):
    """用临时 risk_config.yaml 的 RiskManager"""
    config = tmp_path / "risk_config.yaml"
    config.write_text(DEFAULT_RISK_YAML)
    return RiskManager(config_path=str(config))
```

### 集成测试（tests/integration/conftest.py）

```python
@pytest.fixture(scope="session")
def live_config():
    """读真实 .env，没有 key 则 skip 整个 session"""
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
```

---

## 单元测试覆盖范围

### Tier 1 — 核心业务（≥85% 覆盖率）

#### risk_manager.py（~18 用例）

- check_order 各验证规则：symbol 白名单、仓位上限百分比
- record_trade_result 累计亏损 + 连续亏损计数
- circuit breaker 触发条件：session loss 超限、consecutive loss 超限
- circuit breaker 恢复：resume() 重置
- risk_config.yaml 热加载：修改文件后下次 check 读到新值
- emergency_close_all 调用链

#### exchange_client.py（~20 用例）

- factory 选择正确 ccxt 类：4 交易所 × 2 市场 = 8 种组合
- 不支持的交易所抛 ValueError
- place_order 参数校验：market 单不接受 price、limit 单必须有 price
- place_stop_order 参数校验
- place_tpsl_order：spot 市场抛 NotImplementedError
- get_realized_pnl 的 per-exchange 分支（kucoin/binance/其他）
- 各方法 ccxt 返回值正确映射为简化 dict
- get_positions / set_leverage / set_margin_mode spot 市场抛 NotImplementedError

#### persistence.py（~12 用例）

- log_message 写 JSONL 格式正确（含 timestamp、role、content）
- get_recent_messages 时间过滤 + limit
- log_trade / get_trades / get_trade_summary 统计逻辑
- memory YAML 读 / 写 / 删
- 目录不存在时自动创建
- 空文件 / 空目录的边界情况

### Tier 2 — 重要功能（≥80% 覆盖率）

#### autonomous.py（~15 用例）

- add_rule / remove_rule 状态管理
- fire_rule 在 paused / circuit_broken 状态时跳过
- time trigger 注册正确的 APScheduler job
- price trigger 注册 stream alert + callback re-arm
- state 持久化到 YAML → 恢复后规则不丢
- start / stop / pause / resume 状态转换
- get_status 返回值格式

#### exchange_tools.py（~25 用例）

- 每个 handler 的正常路径（选代表性的 10 个详测）
- ccxt 异常转中文错误字符串（AuthenticationError、NetworkError、BadSymbol、InsufficientFunds、OrderNotFound）
- execute_tool 分发：未知工具名返回 "未知工具"
- 需要 clients 子组件但缺失时的错误处理（risk=None、store=None 等）

#### notifier.py（~8 用例）

- send 成功：Telegram + 飞书各自独立
- send 失败：网络错误
- rate limiting：连续 11 次调用，第 11 次被拒
- 未配置时返回 "no backends configured"
- is_configured / status 正确反映配置状态

### Tier 3 — 简单模块（≥70% 覆盖率）

#### config.py（~8 用例）

- load_exchange_config 各交易所读正确的 env var
- 缺少 API_KEY / API_SECRET 抛 EnvironmentError
- kucoin/okx 缺少 PASSPHRASE 抛 EnvironmentError
- binance/bybit 无 PASSPHRASE 不报错
- futures_api_key 回退到 api_key
- load_config() 向后兼容别名

#### exchange_stream.py（~8 用例）

- add_price_alert / remove_alert / list_alerts 基本操作
- _check_alerts 触发条件：above ≥、below ≤
- 已触发的 alert 不重复触发
- callback 被调用
- direction 非法值抛 ValueError
- get_latest_price 返回正确值

#### system_prompt.py（~3 用例）

- 4 个交易所名称正确填入模板
- 未知交易所用大写 fallback
- SYSTEM_PROMPT 常量 == get_system_prompt("kucoin")

#### agent.py（~5 用例）

- _execute_with_risk：ORDER_TOOLS 调用 risk.check_order
- risk 拦截时返回 "🚫 风控拦截" 字符串
- 非 order 工具不走 risk check
- 成功的 order 调用 store.log_trade
- reset() 清空 _messages

---

## 集成测试覆盖范围

所有测试标记 `@pytest.mark.integration`，超时 30 秒。

### test_spot.py

- test_balance — 查询余额，返回 dict
- test_ticker — 查询 BTC/USDT 行情，last > 0
- test_place_and_cancel — 挂市价 50% 限价单 → 查状态为 open → 撤单 → 确认 canceled

### test_futures.py

- test_futures_balance — 查询合约余额
- test_futures_ticker — 查询 BTC/USDT:USDT 行情
- test_positions — 查询持仓，返回 list

### test_stream.py

- test_websocket_price — 启动 stream → 订阅 BTC/USDT → 5 秒内收到价格 → 停止
- test_price_alert_trigger — 设置当前价 ±1% 的 alert → 等待触发 → 验证 fired

---

## pytest 配置

### pytest.ini

```ini
[pytest]
testpaths = tests
markers =
    integration: requires real API keys and network
    manual: requires real funds, run explicitly only
addopts = -m "not integration and not manual" -v --tb=short
```

### requirements-dev.txt

```
-r requirements.txt
pytest>=8.0.0
pytest-cov>=5.0.0
pytest-timeout>=2.3.0
```

---

## 覆盖率目标

| 模块 | 目标 |
|------|------|
| risk_manager.py | ≥90% |
| persistence.py | ≥90% |
| config.py | ≥95% |
| exchange_client.py | ≥85% |
| notifier.py | ≥85% |
| autonomous.py | ≥80% |
| exchange_tools.py | ≥75% |
| 其余（agent, stream, system_prompt） | ≥70% |
| **项目整体** | **≥80%** |

---

## 运行约定

| 命令 | 场景 | 跑什么 |
|------|------|--------|
| `pytest` | 日常开发 | 只跑 unit（~122 用例，秒级） |
| `pytest tests/unit/test_risk_manager.py` | 改了某个模块 | 只跑该模块 |
| `pytest -m integration` | 部署前 / 换 API key 后 | 集成测试（需要 .env） |
| `pytest -m manual` | 偶尔手动验证 | 花钱测试 |
| `pytest --cov=. --cov-report=term-missing` | 查覆盖率 | unit + 覆盖率 |

---

## 预估工作量

| 阶段 | 内容 | 用例数 |
|------|------|--------|
| 基础设施 | pytest.ini、conftest.py × 3、requirements-dev.txt | — |
| Unit Tier 1 | risk_manager、exchange_client、persistence | ~50 |
| Unit Tier 2 | autonomous、exchange_tools、notifier | ~48 |
| Unit Tier 3 | config、stream、system_prompt、agent | ~24 |
| Integration | spot、futures、stream | ~8 |
| Manual 改造 | 标记现有 smoke_test、test_extended | — |
| **总计** | | **~130** |
