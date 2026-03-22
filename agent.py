"""Core conversation loop for the KuCoin trading agent."""

import os
import anthropic
from config import Config
from kucoin_client import KuCoinClient
from notifier import Notifier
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
        self._kucoin_clients = {
            "spot": KuCoinClient(market="spot", config=config),
            "futures": KuCoinClient(market="futures", config=config),
            "stream": self._stream,
            "notifier": self._notifier,
        }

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
                return self._extract_text(response.content)

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        result = execute_tool(
                            tool_name=block.name,
                            tool_input=block.input,
                            clients=self._kucoin_clients,
                        )
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                        })
                self._messages.append({"role": "user", "content": tool_results})
                continue

            return f"[意外停止: {response.stop_reason}]"

    def reset(self) -> None:
        """Clear conversation history to start a fresh session."""
        self._messages.clear()

    @staticmethod
    def _extract_text(content: list) -> str:
        parts = [block.text for block in content if hasattr(block, "text")]
        return "\n".join(parts) if parts else ""
