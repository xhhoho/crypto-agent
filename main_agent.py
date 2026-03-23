"""CLI entry point for the crypto trading agent.

Run:
    python main_agent.py

Environment:
    TRADING_EXCHANGE  — exchange to connect to (default: kucoin)
                        supported: kucoin, binance, bybit, okx

Commands:
    exit / quit / q  — exit the session
    reset            — clear conversation history
"""

import os
from config import load_exchange_config
from agent import TradingAgent

_EXCHANGE_DISPLAY = {
    "kucoin": "KuCoin",
    "binance": "Binance",
    "bybit": "Bybit",
    "okx": "OKX",
}

EXIT_COMMANDS = {"exit", "quit", "q", "退出"}
RESET_COMMANDS = {"reset", "重置"}


def main() -> None:
    exchange = os.getenv("TRADING_EXCHANGE", "").lower()
    if not exchange:
        raise EnvironmentError(
            "Missing TRADING_EXCHANGE in .env (supported: kucoin, binance, bybit, okx)"
        )
    exchange_display = _EXCHANGE_DISPLAY.get(exchange, exchange.upper())

    config = load_exchange_config(exchange)
    agent = TradingAgent(config, exchange)
    agent.start_stream()

    banner = f"""
╔════════════════════════════════════════════╗
║     {exchange_display} Trading Agent  v13              ║
║     输入 exit 退出，reset 重置对话          ║
║     支持实时价格提醒 + 自主执行规则         ║
╚════════════════════════════════════════════╝
"""
    print(banner)

    try:
        while True:
            try:
                user_input = input("你: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n再见！")
                break

            if not user_input:
                continue

            if user_input.lower() in EXIT_COMMANDS:
                print("再见！")
                break

            if user_input.lower() in RESET_COMMANDS:
                agent.reset()
                print("对话已重置，开始新会话\n")
                continue

            try:
                reply = agent.chat(user_input)
                print(f"\nAgent: {reply}\n")
            except Exception as e:
                print(f"\n[错误] {e}\n")
    finally:
        agent.stop_stream()


if __name__ == "__main__":
    main()
