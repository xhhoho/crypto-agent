# Crypto Trading Agent v13 Implementation Plan — Multi-Exchange Support

> **For agentic workers:** Use superpowers:executing-plans to implement task-by-task.

**Goal:** 同一套 Agent 代码接入多个交易所，通过 `TRADING_EXCHANGE` 环境变量切换，业务逻辑不改动。

**Spec:** `docs/superpowers/specs/2026-03-22-kucoin-trading-agent-roadmap.md#v13`

**关键约束:**
- `kucoin_client.py` / `stream.py` / `tools/kucoin_tools.py` 保留（不删）作为历史参考
- `risk_manager.py`、`persistence.py`、`autonomous.py`、`notifier.py` 不改动（已是交易所无关）
- KuCoin 现有 `.env` 格式（`KUCOIN_API_KEY` 等）向后兼容，升级后无需改 `.env`
- 所有新文件的 public interface 与被替换的旧文件完全相同

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `config.py` | Modify | `ExchangeConfig` + `load_exchange_config(exchange)` 动态读取 env var |
| `exchange_client.py` | Create | `ExchangeClient` — factory 按 exchange+market 选 ccxt 类 |
| `exchange_stream.py` | Create | `ExchangeStream` — factory 按 exchange 选 ccxt.pro 类 |
| `tools/exchange_tools.py` | Create | 去掉 KuCoin 硬编码的工具描述，import 改为 exchange_client |
| `system_prompt.py` | Modify | `get_system_prompt(exchange)` 动态填入交易所名 |
| `agent.py` | Modify | 接受 exchange 参数，使用新模块，`_kucoin_clients` → `_clients` |
| `main_agent.py` | Modify | 读 `TRADING_EXCHANGE` env var，更新 banner 至 v13 |
| `.env.example` | Modify | 补充 Binance/Bybit/OKX 模板 + `TRADING_EXCHANGE` 变量 |

---

## Task 1: 更新 config.py

**Files:** `config.py`

- [ ] **Step 1: 定义 `ExchangeConfig` dataclass**

```python
@dataclass
class ExchangeConfig:
    exchange: str
    api_key: str
    api_secret: str
    passphrase: str = ""
    futures_api_key: str = ""      # KuCoin only
    futures_api_secret: str = ""
    futures_passphrase: str = ""
```

`__post_init__` 中：如果 futures_* 为空则 fallback 到 spot credentials（KuCoin 以外的交易所共用一套 key）。

- [ ] **Step 2: 实现 `load_exchange_config(exchange)`**

```python
def load_exchange_config(exchange: str = "kucoin") -> ExchangeConfig:
    exc = exchange.upper()
    api_key    = os.getenv(f"{exc}_API_KEY", "")
    api_secret = os.getenv(f"{exc}_API_SECRET", "")
    passphrase = os.getenv(f"{exc}_PASSPHRASE", "")
    # 必填检查
    if not api_key: raise EnvironmentError(...)
    if not api_secret: raise EnvironmentError(...)
    if exchange.lower() in {"kucoin", "okx"} and not passphrase:
        raise EnvironmentError(...)
    # KuCoin futures-specific
    futures_api_key    = os.getenv(f"{exc}_FUTURES_API_KEY", "")
    futures_api_secret = os.getenv(f"{exc}_FUTURES_API_SECRET", "")
    futures_passphrase = os.getenv(f"{exc}_FUTURES_PASSPHRASE", "")
    return ExchangeConfig(exchange=exchange.lower(), ...)
```

- [ ] **Step 3: 保留 backward-compat alias**

```python
Config = ExchangeConfig          # 旧代码 from config import Config 不报错
def load_config(): return load_exchange_config("kucoin")
```

- [ ] **Step 4: 验证**

```bash
python -c "from config import load_config, ExchangeConfig; c=load_config(); print(c.exchange)"
# 期望输出: kucoin
```

- [ ] **Step 5: Commit**

```bash
git add config.py
git commit -m "feat: v13 config — ExchangeConfig + load_exchange_config factory"
```

---

## Task 2: 创建 exchange_client.py

**Files:** `exchange_client.py`

- [ ] **Step 1: 实现 `_build_creds(config, use_futures)` 辅助函数**

根据 `use_futures` flag 选 spot 或 futures credentials，如有 passphrase 则加入 dict。

- [ ] **Step 2: 实现 `_make_ccxt_exchange(exchange, market, config)` factory**

```
kucoin  + spot    → ccxt.kucoin(spot creds)
kucoin  + futures → ccxt.kucoinfutures(futures creds)
binance + spot    → ccxt.binance(creds)
binance + futures → ccxt.binance(creds + options={'defaultType':'future'})
bybit   + futures → ccxt.bybit(creds + options={'defaultType':'linear'})
okx     + futures → ccxt.okx(creds + options={'defaultType':'swap'})
```

- [ ] **Step 3: 实现 `ExchangeClient` 类**

构造器接受 `(exchange, market, config)`，其余所有方法与 `KuCoinClient` 完全一致（复制实现）。

`get_realized_pnl` 分 exchange 处理：
- kucoin → `fetch_ledger` 全量求和
- binance → `fetch_income_history(incomeType=REALIZED_PNL)`
- bybit/okx → `fetch_ledger` 全量求和

- [ ] **Step 4: 加 backward-compat alias**

```python
KuCoinClient = ExchangeClient
```

- [ ] **Step 5: 验证语法**

```bash
python -m py_compile exchange_client.py && echo "OK"
```

- [ ] **Step 6: Commit**

```bash
git add exchange_client.py
git commit -m "feat: v13 ExchangeClient — factory for kucoin/binance/bybit/okx REST"
```

---

## Task 3: 创建 exchange_stream.py

**Files:** `exchange_stream.py`

- [ ] **Step 1: 实现 `_make_spot_exchange` / `_make_futures_exchange` factory**

```
kucoin  spot    → ccxtpro.kucoin
kucoin  futures → ccxtpro.kucoinfutures
binance futures → ccxtpro.binance(options={'defaultType':'future'})
bybit   futures → ccxtpro.bybit(options={'defaultType':'linear'})
okx     futures → ccxtpro.okx(options={'defaultType':'swap'})
```

- [ ] **Step 2: 实现 `ExchangeStream` 类**

构造器接受 `(exchange, config)`，内部逻辑与 `KuCoinStream` 完全一致。

`_async_main` 中用 factory 创建 `self._spot` / `self._futures`（不再硬编码 `ccxtpro.kucoin`）。

保留 `PriceAlert` dataclass（含 `callback` field）和 `_check_alerts` 中的 callback 调用。

- [ ] **Step 3: 加 backward-compat alias**

```python
KuCoinStream = ExchangeStream
```

- [ ] **Step 4: 验证**

```bash
python -c "from exchange_stream import ExchangeStream; print('OK')"
```

- [ ] **Step 5: Commit**

```bash
git add exchange_stream.py
git commit -m "feat: v13 ExchangeStream — factory for kucoin/binance/bybit/okx WebSocket"
```

---

## Task 4: 创建 tools/exchange_tools.py

**Files:** `tools/exchange_tools.py`

- [ ] **Step 1: 复制 `tools/kucoin_tools.py`，改动如下**

  1. 模块 docstring：去掉 "KuCoin"
  2. import 改为 `from exchange_client import ExchangeClient`
  3. 唯一的 KuCoin 硬编码描述：`"交易对，KuCoin 撤单必须提供"` → `"交易对，撤单必须提供"`
  4. handlers 注释中 `KuCoinClient` → `ExchangeClient`

- [ ] **Step 2: 验证工具数量不变**

```bash
python -c "from tools.exchange_tools import TOOL_SCHEMAS; print(len(TOOL_SCHEMAS))"
# 期望：34
```

- [ ] **Step 3: Commit**

```bash
git add tools/exchange_tools.py
git commit -m "feat: v13 exchange_tools — exchange-agnostic tool descriptions"
```

---

## Task 5: 更新 system_prompt.py

**Files:** `system_prompt.py`

- [ ] **Step 1: 将 `SYSTEM_PROMPT` 改为模板字符串，参数化交易所名称**

```python
_PROMPT_TEMPLATE = """你是一个专业的 {exchange_display} 加密货币交易助手..."""

def get_system_prompt(exchange: str = "kucoin") -> str:
    display = {"kucoin": "KuCoin", "binance": "Binance",
               "bybit": "Bybit", "okx": "OKX"}.get(exchange.lower(), exchange.upper())
    return _PROMPT_TEMPLATE.format(exchange_display=display)

SYSTEM_PROMPT = get_system_prompt("kucoin")   # backward compat
```

- [ ] **Step 2: 验证**

```bash
python -c "
from system_prompt import get_system_prompt, SYSTEM_PROMPT
assert 'KuCoin' in get_system_prompt('kucoin')
assert 'Binance' in get_system_prompt('binance')
assert 'KuCoin' in SYSTEM_PROMPT
print('OK')
"
```

- [ ] **Step 3: Commit**

```bash
git add system_prompt.py
git commit -m "feat: v13 system_prompt — get_system_prompt(exchange) dynamic exchange name"
```

---

## Task 6: 更新 agent.py

**Files:** `agent.py`

- [ ] **Step 1: 更新 import**

```python
from exchange_client import ExchangeClient
from exchange_stream import ExchangeStream
from system_prompt import get_system_prompt
from tools.exchange_tools import TOOL_SCHEMAS, execute_tool
```

- [ ] **Step 2: `__init__` 接受 `exchange` 参数**

```python
def __init__(self, config: ExchangeConfig, exchange: str = "kucoin") -> None:
    self._exchange = exchange.lower()
    ...
    self._stream = ExchangeStream(exchange, config)
    self._clients = {
        "spot": ExchangeClient(exchange, "spot", config),
        "futures": ExchangeClient(exchange, "futures", config),
        ...
    }
```

- [ ] **Step 3: `chat()` 中 system prompt 改为动态**

```python
system=get_system_prompt(self._exchange),
```

- [ ] **Step 4: 验证**

```bash
python -c "from agent import TradingAgent; print('OK')"
```

- [ ] **Step 5: Commit**

```bash
git add agent.py
git commit -m "feat: v13 agent — exchange param, ExchangeClient/Stream, dynamic system prompt"
```

---

## Task 7: 更新 main_agent.py + .env.example

**Files:** `main_agent.py`, `.env.example`

- [ ] **Step 1: 读取 `TRADING_EXCHANGE` env var**

```python
exchange = os.getenv("TRADING_EXCHANGE", "kucoin").lower()
config = load_exchange_config(exchange)
agent = TradingAgent(config, exchange)
```

- [ ] **Step 2: Banner 更新**

```
╔════════════════════════════════════════════╗
║     {exchange_display} Trading Agent  v13  ║
╚════════════════════════════════════════════╝
```

- [ ] **Step 3: 更新 .env.example**

添加：
```
TRADING_EXCHANGE=kucoin

# Binance
# BINANCE_API_KEY=...
# BINANCE_API_SECRET=...

# Bybit
# BYBIT_API_KEY=...
# BYBIT_API_SECRET=...

# OKX
# OKX_API_KEY=...
# OKX_API_SECRET=...
# OKX_PASSPHRASE=...
```

- [ ] **Step 4: 端到端验证**

```bash
python -c "
from config import load_exchange_config
from agent import TradingAgent
print('import chain OK')
"
```

- [ ] **Step 5: Commit**

```bash
git add main_agent.py .env.example
git commit -m "feat: v13 complete — TRADING_EXCHANGE env var, v13 banner, .env.example"
```

---

## v13 Success Criteria

- [ ] `TRADING_EXCHANGE=kucoin python main_agent.py` — KuCoin 正常连接
- [ ] `TRADING_EXCHANGE=binance python main_agent.py` — 系统提示显示 Binance（无需实际 Binance key 即可启动，连接失败为预期）
- [ ] 现有 `.env`（`KUCOIN_*` 变量）无需修改即可运行
- [ ] `from config import Config, load_config` — backward-compat 不报错
- [ ] `from kucoin_client import KuCoinClient` — 旧文件仍可 import（保留）
- [ ] `from exchange_client import ExchangeClient` — 新文件可 import
- [ ] `from exchange_stream import ExchangeStream` — 新文件可 import
- [ ] `from tools.exchange_tools import TOOL_SCHEMAS` — 34 个工具
- [ ] `risk_manager.py`、`persistence.py`、`autonomous.py`、`notifier.py` 无任何改动
