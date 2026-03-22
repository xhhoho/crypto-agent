# Design: KuCoin Trading Agent v12 — Strategy & Intelligent Trading

**Date:** 2026-03-23
**Status:** DRAFT

---

## Goal

在现有 Agent 之上增加两层能力：

1. **市场感知**：Agent 能拉取 K 线数据、计算技术指标（RSI、EMA、MACD、布林带），以结构化方式呈现市场状态，供 Claude 推理
2. **策略引擎**：定义、存储、启停命名策略（DCA、网格、趋势跟踪、均值回归、自定义），内部复用 v9 AutonomousAgent 执行触发，策略层负责语义和指标条件裁量

---

## Architecture

```
用户（自然语言）
    ↓
TradingAgent.chat()
    ↓
Claude 工具调用
    │
    ├── analyze_market(symbol, timeframe)       ← [新] 市场分析
    │     KuCoinClient.get_ohlcv()
    │       → Indicators.compute()
    │         → 格式化字符串快照（Claude 直接读取推理）
    │
    ├── StrategyEngine 工具                     ← [新] 策略管理
    │     create/start/stop/remove/list/update/performance
    │     → 内部向 AutonomousAgent 注册规则
    │     → 策略触发时：先计算指标 → 条件满足 → _execute_with_risk()
    │
    ├── AutonomousAgent (v9)                    ← 不改动
    │     时间/价格触发、fire_rule、状态机
    │
    └── RiskManager (v7)                        ← 不改动
          所有执行仍过风控
```

**分工边界**

| 层 | 职责 |
|----|------|
| v9 AutonomousAgent | 触发（时间/价格）、fire_rule 状态机、通知、持久化规则 |
| v12 StrategyEngine | 策略语义、指标条件裁量、strategy_id 注入、绩效统计 |
| v12 Indicators | OHLCV 拉取 + 纯 Python 指标计算，pandas-ta 可选增强 |

---

## 新增 / 修改文件

| 文件 | 变更 | 说明 |
|------|------|------|
| `indicators.py` | 新建 | `Indicators` 类：OHLCV 拉取 + RSI/EMA/MACD/BB/SMA/ATR 计算 |
| `strategy.py` | 新建 | `StrategyEngine` 类：策略 CRUD、生命周期、触发逻辑、绩效 |
| `kucoin_client.py` | 修改 | 新增 `get_ohlcv(symbol, timeframe, limit)` 方法 |
| `tools/kucoin_tools.py` | 修改 | 新增 9 个工具 schema + handler |
| `agent.py` | 修改（最小） | 初始化 `StrategyEngine` + `Indicators`，注入 `clients` dict |
| `data/strategies.yaml` | 运行时创建 | 策略持久化，gitignored |

**`agent.py` 的最小修改：**

```python
# 在 __init__ 中，AutonomousAgent 初始化之后追加：
from indicators import Indicators
from strategy import StrategyEngine
self._indicators = Indicators(self._kucoin_clients)
self._strategy_engine = StrategyEngine(
    autonomous=self._autonomous,
    clients=self._kucoin_clients,
)
self._kucoin_clients["indicators"] = self._indicators
self._kucoin_clients["strategy_engine"] = self._strategy_engine
```

**启动顺序（`main_agent.py` 的 `main()`）：**

```python
agent.start_stream()         # v4: 启动 WebSocket
agent._autonomous.start()    # v9: 启动 APScheduler（scheduler 不为 None 后）
agent._strategy_engine.restore()  # v12: 重注册已保存策略的规则（依赖 scheduler 已启动）
```

`restore()` 必须在 `autonomous.start()` 之后调用，否则 APScheduler 的 `scheduler` 为 `None`，时间触发规则静默不注册。

`execute_tool()` 通过 `clients` dict 访问所有对象，`kucoin_tools.py` 新增的 handler 从 `clients["strategy_engine"]` 和 `clients["indicators"]` 取实例，符合现有模式。

---

## indicators.py

### 接口

```python
class Indicators:
    def __init__(self, clients: dict) -> None: ...

    def get_ohlcv(self, market: str, symbol: str,
                  timeframe: str = "1h", limit: int = 100) -> list[list]:
        """返回 ccxt 标准格式：[[timestamp_ms, open, high, low, close, volume], ...]"""

    def compute(self, ohlcv: list[list], config: dict | None = None) -> dict:
        """
        ohlcv: ccxt 标准 list-of-lists，索引 0=ts 1=open 2=high 3=low 4=close 5=vol
        config: {"rsi_period": 14, "fast_ema": 9, "slow_ema": 21, ...}（可选，有默认值）
        返回: {
            "close": float,        # 最新收盘价
            "rsi": float,          # RSI(14)
            "ema_fast": float,     # EMA(9)
            "ema_slow": float,     # EMA(21)
            "macd": float,         # MACD 线
            "macd_signal": float,
            "macd_hist": float,
            "bb_upper": float,     # 布林上轨
            "bb_mid": float,
            "bb_lower": float,
            "atr": float,
        }
        """

    def format_snapshot(self, market: str, symbol: str, timeframe: str,
                        ohlcv: list[list], indicators: dict) -> str:
        """返回给 Claude 的格式化字符串（Claude 读取此字符串进行推理）"""
```

### 指标列表

| 指标 | 默认参数 |
|------|----------|
| SMA | period=20 |
| EMA fast/slow | period=9 / 21 |
| RSI | period=14 |
| MACD | fast=12, slow=26, signal=9 |
| Bollinger Bands | period=20, std=2 |
| ATR | period=14 |

### 实现策略

- **纯 Python**（无额外依赖）为基线，~150 行
- 启动时检测 `pandas-ta`，若已安装则用它计算，结果格式相同（统一返回 dict）
- `compute()` 对长度不足的 OHLCV（少于最长 period）返回 None 值而不报错

### analyze_market 工具返回格式（字符串，Claude 直接读取）

```
BTC/USDT  1h  最近100根K线  更新: 2026-03-23 14:00 UTC

价格
  最新: 84,230  24h涨跌: +2.3%  成交量: 1,234 BTC

趋势指标
  EMA9:  84,100  EMA21: 83,500  → 多头排列
  MACD:  线=+145  信号=+120  柱=+25  → 动能向上

超买超卖
  RSI(14): 62.3  → 中性偏强（<70 未超买）

波动率
  布林带: 上=86,000  中=83,800  下=81,600  带宽=5.2%
  ATR(14): 1,240 USDT

市场结构
  当前价在布林中轨上方，距上轨 2.1%
  EMA9 > EMA21，趋势向上
```

---

## strategy.py — StrategyEngine

### 构造函数

```python
class StrategyEngine:
    def __init__(self, autonomous: AutonomousAgent, clients: dict) -> None:
        self._autonomous = autonomous   # 用于注册/移除规则
        self._clients = clients         # spot, futures, indicators, store, notifier, risk
        self._strategies: list[dict] = []
        self._lock = threading.Lock()
        self._next_id = 1
        self._load_state()              # 从 strategies.yaml 恢复
```

### 启动时恢复

`agent.py` 在初始化完成后调用 `strategy_engine.restore()`，该方法遍历所有 `enabled=true` 的策略，重新向 AutonomousAgent 注册规则，生成新的 rule_id 并更新到 `strategies.yaml`。规则 ID 在 `strategies.yaml` 中持久化（字段名 `rule_ids: [3, 4]`，无下划线前缀）。重启后旧 rule_id 无效，`restore()` 负责清理并重建。

### 策略通用字段

```yaml
id: 1
name: "BTC定投"
type: dca                  # dca | grid | trend | mean_reversion | custom
symbol: BTC/USDT
market: spot
enabled: true
auto_execute: true
created_at: "2026-03-23T10:00:00+00:00"
fire_count: 0
skip_count: 0              # guard 条件不满足时跳过的次数
last_fired: null
rule_ids: [3]              # AutonomousAgent 中对应规则的 ID，持久化
# 策略类型特有字段见下方
```

### strategy_id 注入到 trades.jsonl

策略触发时，`StrategyEngine` 将 `strategy_id` 写入 rule 的 `params` dict：

```python
params = {**strategy["params"], "_strategy_id": strategy["id"]}
```

`agent._execute_with_risk()` 调用 `self._store.log_trade()` 时，将 `tool_input` 原样写入（含 `_strategy_id`）。`get_strategy_performance` 从 trades.jsonl 按 `_strategy_id` 过滤统计。

### 五种策略类型

#### 1. DCA（定投）

```yaml
type: dca
amount_usdt: 100
order_type: market
interval_seconds: 3600       # OR cron: "0 9 * * *"
# 可选 Claude 裁量条件
guard_rsi: true
rsi_max: 70
rsi_period: 14
timeframe: 1h
```

触发逻辑：时间到 → 拉 OHLCV → 计算 RSI → RSI ≤ rsi_max 则下市价单，否则记录跳过（`skip_count += 1`）+ 发通知

注册到 AutonomousAgent：1 条 `time` 规则，action=`place_order`，StrategyEngine 的 wrapper callable 包裹指标检查逻辑

#### 2. 网格交易

```yaml
type: grid
lower_price: 75000
upper_price: 90000
grid_count: 10              # 生成 9 个价格间隔
amount_per_grid: 0.001      # 每格数量
grid_state: {}              # {price_level: "buy_pending"|"sell_pending"|"filled"}
```

触发逻辑（简化，避免 fill-event 复杂性）：
- 创建时：计算 N 个网格价格，在当前价以下注册 buy price alerts，以上注册 sell price alerts
- 每个 price alert 的 callback：执行对应方向的下单，然后在对向价格注册新的 price alert（通过 v4 re-arm 机制）
- 网格状态不依赖 fill 检测；price alert 触发即视为"价格达到"，直接下限价单（挂单不保证成交，用户知悉此简化）
- `grid_state` 记录当前已注册的 alert 方向，持久化到 strategies.yaml

注册到 AutonomousAgent：N 条 `price` 规则（初始为当前价以下的 buy 格 + 以上的 sell 格）

#### 3. 趋势跟踪（EMA 金叉/死叉）

```yaml
type: trend
timeframe: 4h
fast_ema: 9
slow_ema: 21
amount: 0.01
check_interval_seconds: 14400
position_state: none           # none | long，持久化到 strategies.yaml
```

触发逻辑：定时检查 → 计算 EMA fast/slow：
- 金叉（fast > slow）且 `position_state=none` → 做多 → `position_state=long`
- 死叉（fast < slow）且 `position_state=long` → 平仓 → `position_state=none`

并发安全：AutonomousAgent 的状态机在 `executing` 时阻止重入，trend 策略依赖此保护，无需额外锁

注册到 AutonomousAgent：1 条 `time` 规则

#### 4. 均值回归（RSI 超买超卖）

```yaml
type: mean_reversion
timeframe: 1h
rsi_period: 14
oversold: 30
overbought: 70
amount: 0.001
check_interval_seconds: 3600
```

触发逻辑：定时检查 RSI → RSI < oversold 时买入，RSI > overbought 时卖出

注册到 AutonomousAgent：1 条 `time` 规则

#### 5. 自定义策略

```yaml
type: custom
description: "用户原始自然语言描述"
# Claude 在 create_strategy 时将描述翻译为以下字段之一：
# - 若能对应到 dca/grid/trend/mean_reversion → 内部转换为对应类型
# - 若无法对应 → type 保留 custom，auto_execute 强制 false
#   trigger: time|price（取用户描述中最接近的触发方式）
#   action: place_order 或 send_notification
#   params: {...}
# Claude 若不确定，应说明不确定之处并让用户确认参数
```

### Claude 裁量的两种模式

| 模式 | 触发时行为 |
|------|-----------|
| `auto_execute: false` | 触发 → 拉指标 → 通过 Notifier 推送格式化快照 + 操作建议，用户在对话中决定 |
| `auto_execute: true` | 触发 → 拉指标 → **代码层**判断指标条件 → 满足则 `_execute_with_risk()`，否则记录跳过 |

**说明**：`auto_execute: true` 的"裁量"是纯代码逻辑（指标数值比较），不在后台线程调用 Claude API（避免线程安全和延迟问题）。Claude 的真实推理发生在**交互模式**：用户在对话中要求分析，Claude 调用 `analyze_market` 工具获取快照字符串，自主推理后决定是否下单。

### 绩效统计

`get_strategy_performance(strategy_id)` 从 `trades.jsonl` 过滤 `_strategy_id == strategy_id`，返回：
- total_trades, skip_count, fire_count
- buy_count / sell_count
- total_amount_usdt（amount × price 估算）
- first_fired / last_fired
- 注：PnL 精确计算需持仓成本追踪，留 v13

### YAML 原子写入

`_save_state()` 先写入 `data/strategies.yaml.tmp`，再 `os.replace(tmp, strategies.yaml)` 原子替换，防止 crash 导致文件损坏。`update_strategy()` 的 stop → 更新 → start 流程每步后均写 YAML，若 crash 后处于 stopped 状态，下次启动时 `enabled=true` 但无 rule_ids → `restore()` 自动重新注册。

---

## 新增 Agent 工具（9 个）

| 工具 | 输入 | 返回类型 | 说明 |
|------|------|----------|------|
| `get_ohlcv` | market, symbol, timeframe, limit | 字符串（格式化表格） | 原始 K 线数据 |
| `analyze_market` | market, symbol, timeframe, limit | 字符串（格式化快照） | OHLCV + 指标，Claude 主要分析入口 |
| `create_strategy` | 见下方 schema | 字符串（含 strategy_id） | 创建策略，不自动启动 |
| `start_strategy` | strategy_id | 字符串 | 向 AutonomousAgent 注册规则，enabled=true |
| `stop_strategy` | strategy_id | 字符串 | 移除规则，保留配置，enabled=false |
| `remove_strategy` | strategy_id | 字符串 | 彻底删除 |
| `list_strategies` | — | 字符串 | 所有策略状态、fire_count、skip_count |
| `update_strategy` | strategy_id, params | 字符串 | stop → 更新参数 → start |
| `get_strategy_performance` | strategy_id | 字符串 | 从 trades.jsonl 聚合绩效 |

### create_strategy 工具输入 schema

所有策略特有字段**平铺**在顶层，不嵌套在 `params` 内。工具 schema 按 `type` 区分哪些字段 required。

**DCA 示例：**
```json
{
  "type": "dca",
  "name": "BTC每小时定投",
  "symbol": "BTC/USDT",
  "market": "spot",
  "auto_execute": true,
  "amount_usdt": 100,
  "interval_seconds": 3600,
  "guard_rsi": true,
  "rsi_max": 70,
  "rsi_period": 14,
  "timeframe": "1h"
}
```

**网格示例：**
```json
{
  "type": "grid",
  "name": "BTC网格",
  "symbol": "BTC/USDT",
  "market": "spot",
  "auto_execute": true,
  "lower_price": 75000,
  "upper_price": 90000,
  "grid_count": 10,
  "amount_per_grid": 0.001
}
```

`StrategyEngine.create_strategy()` 内部将顶层字段整合到策略 dict，无需调用方区分通用字段和类型特有字段。

### get_ohlcv 输出格式（字符串）

```
BTC/USDT  spot  1h  最近 10 根（共请求 100 根，显示最新 10 根）

时间(UTC)          开盘      最高      最低      收盘      成交量
2026-03-23 05:00  83,200   83,800   82,900   83,500   312.4 BTC
2026-03-23 06:00  83,500   84,100   83,300   83,900   287.1 BTC
...
2026-03-23 14:00  83,950   84,350   83,800   84,230   198.6 BTC
```

（完整数据用 `analyze_market` 获取，`get_ohlcv` 供需要原始数据时使用）

---

## 数据持久化

```
data/
├── strategies.yaml        ← 新增：策略配置、状态、rule_ids
├── agent_state.yaml       ← v9 已有，AutonomousAgent 规则（strategy 间接写入）
├── trades.jsonl           ← v8 已有，新增 _strategy_id 字段（无策略时无此字段）
└── conversations/         ← v8 已有
```

---

## 依赖

```
# 无新必要依赖（指标用纯 Python 实现）
# 可选增强（安装后自动使用）：
pandas>=2.0.0
pandas-ta>=0.3.14b
```

`requirements.txt` 不新增强制依赖。

---

## 示例对话

```
# 交互式智能分析
你: BTC 现在适合入场吗？
Agent: [调用 analyze_market]
       RSI 62，EMA 多头排列，MACD 柱正值向上扩张。
       距布林上轨仅 2%，短期有回调风险。
       建议：等回调至 EMA9（84,100）附近再入场，止损 81,600（布林下轨）。

# 创建 DCA 策略
你: 帮我设个 BTC 定投，每天早上 9 点买 100 USDT，RSI 超过 70 跳过
Agent: [调用 create_strategy + start_strategy]
       已创建策略 [1] BTC定投，每日 09:00 执行，RSI > 70 时自动跳过。

# 查看策略
你: 我的策略现在状态？
Agent: [调用 list_strategies]
       [1] BTC定投  运行中  已触发 5 次  跳过 1 次

# 网格交易
你: BTC 75000-90000 之间设个 10 格网格，每格 0.001 BTC
Agent: [调用 create_strategy type=grid]
       已创建网格策略 [2]，间距 1,667 USDT，当前价在第 6 格，
       已在 AutonomousAgent 注册 9 条价格提醒。
```

---

## 不在 v12 范围

- **回测**：用历史数据验证策略（v13）
- **PnL 精确计算**：需持仓成本追踪（v13）
- **实时 Claude API 裁量**：后台线程调用 Claude API（线程安全复杂，收益低）
- **多交易所**：仅 KuCoin
- **止盈止损自动追踪**：已有 v3 的 place_tpsl_order，策略层不重复
