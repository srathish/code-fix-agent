"""A thin wrapper around the Anthropic SDK, plus an offline ``MockClient``.

The agent only ever talks to the ``LLMClient`` protocol, so the same loop drives
either a live model (``AnthropicClient``) or a recorded script (``MockClient``).
Keeping the boundary this narrow is what lets the whole thing run and be tested
with zero API keys and zero network access.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Protocol

DEFAULT_MODEL = "claude-sonnet-5"
DEFAULT_MAX_TOKENS = 4096


@dataclass
class ToolCall:
    """A single tool invocation the model asked us to run."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class ModelResponse:
    """A normalised model reply: free text plus any tool calls."""

    text: str
    tool_calls: list[ToolCall]
    stop_reason: str


class LLMClient(Protocol):
    """The only thing the agent depends on. Both clients below satisfy it."""

    def complete(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelResponse:
        ...


class MissingAPIKeyError(RuntimeError):
    """Raised when a live run is attempted without the credentials it needs."""


class AnthropicClient:
    """Adapter over ``anthropic.Anthropic`` returning a ``ModelResponse``."""

    def __init__(self, model: str | None = None, max_tokens: int = DEFAULT_MAX_TOKENS) -> None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise MissingAPIKeyError(
                "ANTHROPIC_API_KEY is not set. Export a key to run live, "
                "or pass --mock to use the bundled offline demo."
            )
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - exercised only without the dep
            raise MissingAPIKeyError(
                "The 'anthropic' package is required for live runs. "
                "Install it with 'pip install -r requirements.txt', or pass --mock."
            ) from exc
        self._client = anthropic.Anthropic()
        self.model = model or os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL)
        self.max_tokens = max_tokens

    def complete(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelResponse:
        response = self._client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            tools=tools,
            messages=messages,
        )
        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        for block in response.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                tool_calls.append(
                    ToolCall(id=block.id, name=block.name, arguments=dict(block.input))
                )
        return ModelResponse(
            text="".join(text_parts),
            tool_calls=tool_calls,
            stop_reason=response.stop_reason or "",
        )


class MockClient:
    """Replays a fixed script of tool calls so the demo needs no API key.

    Each element of ``script`` is one assistant turn: the list of tool calls the
    model would return. When the script is exhausted the client reports that it
    has nothing left to do, which stops the loop cleanly.
    """

    def __init__(self, script: list[list[ToolCall]]) -> None:
        self._script = [list(turn) for turn in script]
        self._turn = 0
        self.model = "mock"

    def complete(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelResponse:
        if self._turn >= len(self._script):
            return ModelResponse(text="No further actions.", tool_calls=[], stop_reason="end_turn")
        calls = self._script[self._turn]
        self._turn += 1
        return ModelResponse(
            text="",
            tool_calls=list(calls),
            stop_reason="tool_use" if calls else "end_turn",
        )
