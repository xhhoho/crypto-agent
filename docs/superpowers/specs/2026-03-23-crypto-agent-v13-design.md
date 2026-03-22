# Design: Crypto Trading Agent v13 — Multi-Exchange Support

**Date:** 2026-03-23
**Status:** APPROVED
**Topic:** Multi-Exchange Support — factory pattern, unified env vars, KuCoin/Binance/Bybit/OKX

---

## Goal

同一套 Agent 代码能接入多个交易所。切换交易所只需修改 `TRADING_EXCHANGE` 环境变量，所有业务逻辑（风控、持久化、自主规则、策略引擎）不改动。

---

## Scope

**In scope:**
- 统一 env var 命名（废弃 `KUCOIN_*`）
- `ExchangeClient` factory — 替换 `kucoin_client.py`
- `ExchangeStream` factory — 替换 `stream.py`
- 支持四个交易所：KuCoin、Binance、Bybit、OKX
- Per-exchange 差异处理：passphrase、futures ccxt 类、market 类型检测
- `get_realized_pnl()` KuCoin 路径保留，其他交易所返回明确提示

**Out of scope:**
- 同时连接多个交易所（单次运行只用一个）
- per-exchange 完整 PnL 实现（留给后续）
- 回测、历史数据

---

## Environment Variables

旧变量（废弃）：`KUCOIN_API_KEY`, `KUCOIN_API_SECRET`, `KUCOIN_PASSPHRASE`, `KUCOIN_FUTURES_API_KEY`, `KUCOIN_FUTURES_API_SECRET`, `KUCOIN_FUTURES_PASSPHRASE`

新变量：

```
TRADING_EXCHANGE=kucoin        # kucoin | binance | bybit | okx

SPOT_API_KEY=...
SPOT_API_SECRET=...
SPOT_PASSPHRASE=...            # KuCoin/OKX 必填，Binance/Bybit 留空或省略

FUTURES_API_KEY=...
FUTURES_API_SECRET=...
FUTURES_PASSPHRASE=...         # 同上
```

`Config` dataclass 字段名不变（`spot_api_key`, `spot_api_secret`, `spot_passphrase` 等），只是从不同 env var 名称读取。`passphrase` 字段改为 `Optional[str]`，缺失时为 `None`。

---

## File Map

| 文件 | 动作 | 责任 |
|------|------|------|
| `config.py` | Modify | 读 `TRADING_EXCHANGE`，加载通用 env var，passphrase 改 Optional |
| `kucoin_client.py` → `exchange_client.py` | Rename + Modify | `ExchangeClient`，`_make_ccxt(exchange, market, config)` factory |
| `stream.py` → `exchange_stream.py` | Rename + Modify | `ExchangeStream`，同样 factory，market 检测 exchange-aware |
| `agent.py` | Modify | 接收 `exchange` 参数，`_kucoin_clients` → `_clients`，导入路径更新 |
| `main_agent.py` | Modify | 读 `TRADING_EXCHANGE`，传给 `TradingAgent`，banner 去掉 KuCoin |
| `system_prompt.py` | Modify | `get_system_prompt(exchange: str) → str` |
| `tools/kucoin_tools.py` → `tools/exchange_tools.py` | Rename + Modify | tool 描述去掉 KuCoin 硬编码，handler 逻辑不变 |
| `.env.example` | Modify | 新 env var 模板，废弃旧变量 |

**不改动：** `risk_manager.py`, `persistence.py`, `autonomous.py`, `notifier.py`, `strategy.py`, `indicators.py`

---

## ExchangeClient

```python
class ExchangeClient:
    def __init__(self, market: str, config: Config) -> None:
        self._market = market
        self._exchange_name = config.exchange
        self._exchange = _make_ccxt(config.exchange, market, config)
```

### `_make_ccxt(exchange, market, config) → ccxt.Exchange`

```python
def _make_ccxt(exchange: str, market: str, config: Config) -> ccxt.Exchange:
    key    = config.spot_api_key    if market == "spot" else config.futures_api_key
    secret = config.spot_api_secret if market == "spot" else config.futures_api_secret
    pw     = config.spot_passphrase if market == "spot" else config.futures_passphrase

    base = {"apiKey": key, "secret": secret, "enableRateLimit": True}
    if pw:
        base["password"] = pw

    exchange = exchange.lower()
    if exchange == "kucoin":
        return (ccxt.kucoin if market == "spot" else ccxt.kucoinfutures)(base)
    elif exchange == "binance":
        return (ccxt.binance if market == "spot" else ccxt.binanceusdm)(base)
    elif exchange == "bybit":
        return ccxt.bybit({**base, "options": {"defaultType": market}})
    elif exchange == "okx":
        return ccxt.okx({**base, "options": {"defaultType": market}})
    else:
        raise ValueError(f"Unsupported exchange: {exchange}")
```

### `get_realized_pnl()` 处理

```python
def get_realized_pnl(self, symbol: str, ...) -> float:
    if self._exchange_name == "kucoin":
        # 现有 fetch_ledger 实现
        ...
    else:
        raise NotImplementedError(
            f"{self._exchange_name} 的已实现盈亏查询暂不支持，请在交易所 App 查看"
        )
```

---

## ExchangeStream

```python
class ExchangeStream:
    def __init__(self, config: Config) -> None:
        self._exchange_name = config.exchange
        self._spot    = _make_ccxtpro(config.exchange, "spot",    config)
        self._futures = _make_ccxtpro(config.exchange, "futures", config)
```

### `_make_ccxtpro(exchange, market, config) → ccxtpro.Exchange`

与 `_make_ccxt` 结构相同，使用 `ccxtpro.*` 类。

### Market 类型检测

旧逻辑（KuCoin 特有）：
```python
market = "futures" if ":" in symbol else "spot"
```

新逻辑（exchange-aware，带 fallback）：
```python
def _detect_market(self, symbol: str) -> str:
    for ex in (self._spot, self._futures):
        if hasattr(ex, "markets") and ex.markets and symbol in ex.markets:
            return ex.markets[symbol].get("type", "spot")
    # fallback：KuCoin 约定
    return "futures" if ":" in symbol else "spot"
```

---

## Config

```python
@dataclass
class Config:
    exchange: str                    # 新增
    spot_api_key: str
    spot_api_secret: str
    spot_passphrase: Optional[str]   # 改为 Optional
    futures_api_key: str
    futures_api_secret: str
    futures_passphrase: Optional[str]

def load_config() -> Config:
    load_dotenv()
    exchange = os.environ.get("TRADING_EXCHANGE", "kucoin").lower()
    return Config(
        exchange=exchange,
        spot_api_key=os.environ["SPOT_API_KEY"],
        spot_api_secret=os.environ["SPOT_API_SECRET"],
        spot_passphrase=os.environ.get("SPOT_PASSPHRASE"),
        futures_api_key=os.environ["FUTURES_API_KEY"],
        futures_api_secret=os.environ["FUTURES_API_SECRET"],
        futures_passphrase=os.environ.get("FUTURES_PASSPHRASE"),
    )
```

---

## agent.py

```python
class TradingAgent:
    def __init__(self, config: Config) -> None:
        exchange = config.exchange
        self._clients = {
            "spot":    ExchangeClient("spot",    config),
            "futures": ExchangeClient("futures", config),
            "stream":  ExchangeStream(config),
            ...
        }
        self._system_prompt = get_system_prompt(exchange)
```

`_kucoin_clients` 全局替换为 `_clients`。

---

## system_prompt.py

```python
def get_system_prompt(exchange: str) -> str:
    return f"""你是一个专业的 {exchange.upper()} 加密货币交易助手..."""
```

---

## tools/exchange_tools.py

- 文件重命名：`kucoin_tools.py` → `exchange_tools.py`
- tool 描述中所有 "KuCoin" 字样改为通用描述
- handler 逻辑不变（已通过 `clients[market]` 抽象，无交易所硬编码）
- `agent.py` 导入路径同步更新

---

## Per-Exchange 差异矩阵

| 项目 | KuCoin | Binance | Bybit | OKX |
|------|--------|---------|-------|-----|
| Spot ccxt 类 | `ccxt.kucoin` | `ccxt.binance` | `ccxt.bybit` | `ccxt.okx` |
| Futures ccxt 类 | `ccxt.kucoinfutures` | `ccxt.binanceusdm` | `ccxt.bybit` + options | `ccxt.okx` + options |
| Passphrase | ✅ 必填 | ❌ | ❌ | ✅ 必填 |
| Futures symbol 格式 | `BTC/USDT:USDT` | `BTC/USDT:USDT` | `BTC/USDT:USDT` | `BTC/USDT:USDT` |
| `get_realized_pnl` | ✅ fetch_ledger | ❌ 暂不支持 | ❌ 暂不支持 | ❌ 暂不支持 |

> 注：ccxt 已标准化 futures symbol 为 `BASE/QUOTE:SETTLE` 格式，market 检测 fallback 的 `:` 逻辑仍适用。

---

## Error Handling

- `TRADING_EXCHANGE` 不在支持列表 → `ValueError` 启动时 fast-fail
- `SPOT_API_KEY` / `SPOT_API_SECRET` 缺失 → `KeyError` 启动时 fast-fail
- `SPOT_PASSPHRASE` 缺失但交易所需要 → ccxt 在首次 API 调用时抛出 `AuthenticationError`，Agent 转告用户
- `get_realized_pnl()` 不支持的交易所 → `NotImplementedError`，工具 handler 捕获后返回中文提示

---

## Migration Guide（.env 迁移）

旧 → 新：
```
KUCOIN_API_KEY         → SPOT_API_KEY
KUCOIN_API_SECRET      → SPOT_API_SECRET
KUCOIN_PASSPHRASE      → SPOT_PASSPHRASE
KUCOIN_FUTURES_API_KEY    → FUTURES_API_KEY
KUCOIN_FUTURES_API_SECRET → FUTURES_API_SECRET
KUCOIN_FUTURES_PASSPHRASE → FUTURES_PASSPHRASE
# 新增：
TRADING_EXCHANGE=kucoin
```

---

## Success Criteria

- [ ] `TRADING_EXCHANGE=kucoin` 行为与 v1–v12 完全一致
- [ ] `TRADING_EXCHANGE=binance` 能正常查余额、下单、订阅 WebSocket
- [ ] 不支持的交易所名称启动时 fast-fail，错误信息明确
- [ ] `get_realized_pnl()` 在非 KuCoin 交易所返回明确中文提示，不崩溃
- [ ] `risk_manager.py`、`persistence.py`、`autonomous.py` 零改动
- [ ] 现有 KuCoin 用户按 migration guide 修改 `.env` 后无需其他变更
