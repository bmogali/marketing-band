"""LLM client protocol and JSON extraction helpers."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@dataclass
class LLMResponse:
    text: str
    model: str
    raw: Any = None


@runtime_checkable
class LLMClient(Protocol):
    """Minimal surface the agents rely on."""

    async def complete(
        self, *, system: str, user: str, model: str | None = None, max_tokens: int = 4096
    ) -> LLMResponse: ...

    async def complete_json(
        self,
        *,
        system: str,
        user: str,
        model: str | None = None,
        max_tokens: int = 4096,
    ) -> dict[str, Any]: ...


_JSON_BLOCK = re.compile(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", re.DOTALL)


def extract_json(text: str) -> dict[str, Any]:
    """Best-effort extraction of a JSON object from an LLM response.

    Handles fenced code blocks, leading/trailing prose, and falls back to the
    first balanced ``{...}`` span. Raises ValueError if nothing parses.
    """

    text = text.strip()
    candidates: list[str] = []

    m = _JSON_BLOCK.search(text)
    if m:
        candidates.append(m.group(1))
    candidates.append(text)

    # First balanced object span.
    start = text.find("{")
    if start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(text[start : i + 1])
                    break

    for cand in candidates:
        try:
            data = json.loads(cand)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            continue
    raise ValueError(f"Could not extract JSON from LLM response: {text[:200]!r}")
