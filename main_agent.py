"""CLI entry point for the KuCoin trading agent.

Run:
    python main_agent.py

Commands:
    exit / quit / q  — exit the session
    reset            — clear conversation history
"""

from config import load_config
from agent import TradingAgent

BANNER = """
╔════════════════════════════════════════════╗
║     KuCoin Trading Agent  v4               ║
║     输入 exit 退出，reset 重置对话          ║
║     支持实时价格提醒（WebSocket）           ║
╚════════════════════════════════════════════╝
"""

EXIT_COMMANDS = {"exit", "quit", "q", "退出"}
RESET_COMMANDS = {"reset", "重置"}


def main() -> None:
    config = load_config()
    agent = TradingAgent(config)
    agent.start_stream()

    print(BANNER)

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
