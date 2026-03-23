# Crypto Trading Agent

A Claude-powered autonomous trading agent supporting KuCoin, Binance, Bybit, and OKX.

## Features

- **Multi-exchange support** — switch exchanges via a single env var (`TRADING_EXCHANGE`)
- **Natural language interface** — chat with the agent to place orders, check balances, manage positions
- **Autonomous rules** — time-based, price-triggered, and event-driven rule execution
- **Risk management** — position size limits, circuit breaker, session loss caps, hot-reload config
- **Persistent state** — conversation history, trade logs, autonomous rules survive restarts
- **Real-time price streaming** — WebSocket price alerts via ccxt.pro
- **Notifications** — Telegram and Feishu webhook support

## Supported Exchanges

| Exchange | Spot | Futures | Notes |
|----------|------|---------|-------|
| KuCoin   | Yes  | Yes     | Requires passphrase |
| Binance  | Yes  | Yes (USD-M) | |
| Bybit    | Yes  | Yes     | |
| OKX      | Yes  | Yes     | Requires passphrase |

## Quick Start

**1. Clone and install dependencies**

```bash
git clone https://github.com/xhhoho/crypto-agent.git
cd crypto-agent
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**2. Configure environment**

```bash
cp .env.example .env
# Edit .env with your API keys
```

**3. Run**

```bash
python main_agent.py
```

## Environment Variables

```bash
# Required
TRADING_EXCHANGE=kucoin       # kucoin | binance | bybit | okx
ANTHROPIC_API_KEY=...

# Spot API
SPOT_API_KEY=...
SPOT_API_SECRET=...
SPOT_PASSPHRASE=...           # KuCoin / OKX only

# Futures API
FUTURES_API_KEY=...
FUTURES_API_SECRET=...
FUTURES_PASSPHRASE=...        # KuCoin / OKX only

# KuCoin legacy (still supported)
KUCOIN_API_KEY=...
KUCOIN_PASSPHRASE=...

# Optional notifications
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
FEISHU_WEBHOOK_URL=...
```

See [`.env.example`](.env.example) for the full template.

## Usage

```
You: Check BTC spot balance
You: Buy 0.001 BTC at limit price 84000
You: Set a rule: buy 0.001 BTC when price drops below 80000
You: Show current positions
You: Show open orders
You: reset    # clear conversation history
You: exit     # quit
```

## Project Structure

```
crypto-agent/
├── main_agent.py        # CLI entry point
├── agent.py             # TradingAgent — Claude API + tool dispatch
├── config.py            # ExchangeConfig loader
├── exchange_client.py   # ccxt exchange client (factory pattern)
├── exchange_stream.py   # ccxt.pro WebSocket stream + price alerts
├── risk_manager.py      # Position limits, circuit breaker, hot-reload
├── autonomous.py        # Background rule engine (time/price/event)
├── persistence.py       # SQLite conversation + trade log
├── notifier.py          # Telegram / Feishu notifications
├── system_prompt.py     # Agent system prompt
├── tools/
│   └── exchange_tools.py  # Tool schemas and handlers
├── tests/
│   ├── unit/            # Unit tests (no external deps)
│   └── integration/     # Integration tests (requires live API keys)
├── requirements.txt
├── requirements-dev.txt
├── risk_config.example.yaml  # Risk limits template (copy to risk_config.yaml)
└── .env.example
```

## Running Tests

```bash
pip install -r requirements-dev.txt

# Unit tests only (default)
pytest

# With coverage
pytest --cov=. --cov-report=term-missing

# Integration tests (requires live API keys in .env)
pytest -m integration

# All tests
pytest -m ""
```

## Risk Management

Edit `risk_config.yaml` to tune limits (hot-reloaded without restart):

```yaml
max_position_pct: 20.0       # max % of balance per order
max_open_orders: 10
max_open_positions: 5
min_order_usdt: 1.0
max_session_loss_usdt: 500.0
max_consecutive_losses: 5
symbol_whitelist: []          # empty = all symbols allowed
emergency_close_enabled: true
```

## License

MIT
