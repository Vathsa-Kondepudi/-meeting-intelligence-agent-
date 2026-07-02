"""
LLM client — thin wrapper around the Anthropic Claude API.
"""

from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()

_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")


class LLMClient:
    """Calls Claude API via the Anthropic SDK."""

    def __init__(self):
        if not _API_KEY:
            raise RuntimeError(
                "ANTHROPIC_API_KEY not set. Add it to .env or export it."
            )
        import anthropic
        self._client = anthropic.Anthropic(api_key=_API_KEY)

    def call(
        self,
        system_prompt: str,
        user_prompt: str,
        tools: list[dict] | None = None,
    ) -> dict:
        """Single-turn LLM call. Returns text + any tool_calls."""
        messages = [{"role": "user", "content": user_prompt}]
        kwargs: dict[str, Any] = {
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 4096,
            "system": system_prompt,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools

        response = self._client.messages.create(**kwargs)
        return self._parse_response(response)

    def continue_with_tool_result(
        self,
        system_prompt: str,
        messages: list[dict],
        tools: list[dict],
    ) -> dict:
        """Continue a conversation after providing tool results."""
        response = self._client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=4096,
            system=system_prompt,
            messages=messages,
            tools=tools,
        )
        return self._parse_response(response)

    @staticmethod
    def _parse_response(response) -> dict:
        tool_calls = []
        text_content = ""
        for block in response.content:
            if block.type == "tool_use":
                tool_calls.append({"name": block.name, "input": block.input, "id": block.id})
            elif block.type == "text":
                text_content += block.text
        return {
            "text": text_content,
            "tool_calls": tool_calls,
            "stop_reason": response.stop_reason,
        }
