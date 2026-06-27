"""Anthropic Claude implementation of the LLM client."""

from __future__ import annotations

from typing import Any

from ..logging_setup import get_logger
from .base import LLMResponse, extract_json

log = get_logger(__name__)


class AnthropicLLM:
    def __init__(self, api_key: str, default_model: str) -> None:
        # Imported lazily so the package works without anthropic installed.
        from anthropic import AsyncAnthropic

        self._client = AsyncAnthropic(api_key=api_key)
        self._default_model = default_model
        self.model_name = default_model

    async def complete(
        self,
        *,
        system: str,
        user: str,
        model: str | None = None,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        mdl = model or self._default_model
        msg = await self._client.messages.create(
            model=mdl,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(
            block.text for block in msg.content if getattr(block, "type", "") == "text"
        )
        return LLMResponse(text=text, model=mdl, raw=msg)

    async def complete_json(
        self,
        *,
        system: str,
        user: str,
        model: str | None = None,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        # Nudge Claude to emit pure JSON and prefill the opening brace.
        sys_json = (
            system
            + "\n\nRespond with a single valid JSON object and nothing else. "
            "Do not wrap it in markdown fences."
        )
        mdl = model or self._default_model
        msg = await self._client.messages.create(
            model=mdl,
            max_tokens=max_tokens,
            system=sys_json,
            messages=[
                {"role": "user", "content": user},
                {"role": "assistant", "content": "{"},
            ],
        )
        text = "{" + "".join(
            block.text for block in msg.content if getattr(block, "type", "") == "text"
        )
        return extract_json(text)
