"""Core conversation loop for the KuCoin trading agent."""

import os
import anthropic
from config import Config
from autonomous import AutonomousAgent
from kucoin_client import KuCoinClient
from notifier import Notifier
from persistence import PersistenceStore
from risk_manager import RiskManager, RiskViolationError
from stream import KuCoinStream
from system_prompt import SYSTEM_PROMPT
from tools.kucoin_tools import TOOL_SCHEMAS, execute_tool


class TradingAgent:
    """Conversational KuCoin trading assistant powered by Claude.

    Maintains conversation history in memory for the duration of the session.
    Each call to chat() appends to the history and returns the assistant's reply.
    """

    def __init__(self, config: Config) -> None:
        self._client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self._model = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")
        self._messages: list[dict] = []
        self._stream = KuCoinStream(config)
        self._notifier = Notifier()
        self._risk = RiskManager()
        self._store = PersistenceStore()
        self._kucoin_clients = {
            "spot": KuCoinClient(market="spot", config=config),
            "futures": KuCoinClient(market="futures", config=config),
            "stream": self._stream,
            "notifier": self._notifier,
            "risk": self._risk,
            "store": self._store,
        }
        self._autonomous = AutonomousAgent(self, self._kucoin_clients)
        self._kucoin_clients["autonomous"] = self._autonomous

    def start_stream(self) -> None:
        """Start the background WebSocket stream."""
        self._stream.start()

    def stop_stream(self) -> None:
        """Stop the background WebSocket stream."""
        self._stream.stop()

    def chat(self, user_input: str) -> str:
        """Send a user message and return the assistant's reply.

        Handles multi-step tool use internally: if Claude responds with tool
        calls, they are executed and fed back until Claude returns a text reply.
        """
        self._messages.append({"role": "user", "content": user_input})
        self._store.log_message("user", user_input)

        while True:
            response = self._client.messages.create(
                model=self._model,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                tools=TOOL_SCHEMAS,
                messages=self._messages,
            )

            self._messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                reply = self._extract_text(response.content)
                self._store.log_message("assistant", reply)
                return reply

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        result = self._execute_with_risk(block.name, block.input)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                        })
                self._messages.append({"role": "user", "content": tool_results})
                continue

            return f"[意外停止: {response.stop_reason}]"

    def _execute_with_risk(self, tool_name: str, tool_input: dict) -> str:
        """Execute a tool call, running risk checks for order tools."""
        ORDER_TOOLS = {"place_order", "place_stop_order", "place_tpsl_order"}
        if tool_name in ORDER_TOOLS:
            try:
                market = tool_input.get("market", "futures" if tool_name == "place_tpsl_order" else "spot")
                self._risk.check_order(
                    market=market,
                    symbol=tool_input.get("symbol", ""),
                    side=tool_input.get("side", "buy"),
                    order_type=tool_input.get("order_type", "market"),
                    amount=tool_input.get("amount", 0),
                    price=tool_input.get("price"),
                    clients=self._kucoin_clients,
                )
            except RiskViolationError as e:
                return f"🚫 风控拦截：{e}"

        result = execute_tool(
            tool_name=tool_name,
            tool_input=tool_input,
            clients=self._kucoin_clients,
        )

        # Persist successful place_order calls
        if tool_name in ORDER_TOOLS and not result.startswith("错误"):
            self._store.log_trade({**tool_input, "tool": tool_name, "result": result[:120]})

        return result

    def reset(self) -> None:
        """Clear conversation history to start a fresh session."""
        self._messages.clear()

    @staticmethod
    def _extract_text(content: list) -> str:
        parts = [block.text for block in content if hasattr(block, "text")]
        return "\n".join(parts) if parts else ""
