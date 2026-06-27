"""LLM abstraction: a small protocol with an Anthropic implementation and a
deterministic stub so the whole pipeline runs with or without an API key."""

from __future__ import annotations

from .base import LLMClient, LLMResponse
from .factory import build_llm

__all__ = ["LLMClient", "LLMResponse", "build_llm"]
