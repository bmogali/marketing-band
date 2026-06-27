"""Ollama implementation of the LLM client (local models, no API key needed).

Talks to a running Ollama server (default http://localhost:11434) via its
``/api/chat`` endpoint. Because this is a single-model local deployment, the
configured model is always used; per-call ``model`` overrides are ignored.
"""

from __future__ import annotations

from typing import Any

import httpx

from ..logging_setup import get_logger
from .base import LLMResponse, extract_json

log = get_logger(__name__)


class OllamaLLM:
    def __init__(self, model: str, base_url: str = "http://localhost:11434",
                 timeout: float = 180.0) -> None:
        self._model = model
        self.model_name = model
        self._base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(base_url=self._base_url, timeout=timeout)

    @staticmethod
    def is_available(base_url: str, timeout: float = 2.0) -> bool:
        """Quick reachability probe so the factory can fall back gracefully."""
        try:
            r = httpx.get(base_url.rstrip("/") + "/api/tags", timeout=timeout)
            return r.status_code == 200
        except Exception:
            return False

    async def _chat(self, *, system: str, user: str, max_tokens: int,
                    json_format: bool) -> str:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {"temperature": 0.4, "num_predict": max_tokens},
        }
        if json_format:
            payload["format"] = "json"
        resp = await self._client.post("/api/chat", json=payload)
        resp.raise_for_status()
        data = resp.json()
        return (data.get("message") or {}).get("content", "")

    async def complete(
        self, *, system: str, user: str, model: str | None = None,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        text = await self._chat(system=system, user=user, max_tokens=max_tokens,
                                json_format=False)
        return LLMResponse(text=text, model=self._model)

    async def complete_json(
        self, *, system: str, user: str, model: str | None = None,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        sys_json = system + ("\n\nRespond with a single valid JSON object only.")
        text = await self._chat(system=sys_json, user=user, max_tokens=max_tokens,
                                json_format=True)
        return extract_json(text)
