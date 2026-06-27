"""Builds the configured LLM client, with graceful fallback to the stub."""

from __future__ import annotations

from ..config import LLMProvider, Settings, get_settings
from ..logging_setup import get_logger
from .base import LLMClient

log = get_logger(__name__)


def _stub() -> LLMClient:
    from .stub import StubLLM

    return StubLLM()


def build_llm(settings: Settings | None = None) -> LLMClient:
    settings = settings or get_settings()
    provider = settings.llm_provider

    if provider is LLMProvider.STUB:
        log.info("LLM provider: StubLLM (deterministic, offline).")
        return _stub()

    if provider is LLMProvider.OLLAMA:
        from .ollama_client import OllamaLLM

        if not OllamaLLM.is_available(settings.ollama_base_url):
            log.warning(
                "Ollama not reachable at %s -> falling back to StubLLM. "
                "Start it with `ollama serve` and `ollama pull %s`.",
                settings.ollama_base_url, settings.ollama_model)
            return _stub()
        log.info("LLM provider: Ollama (%s) at %s",
                 settings.ollama_model, settings.ollama_base_url)
        return OllamaLLM(model=settings.ollama_model,
                         base_url=settings.ollama_base_url)

    # Anthropic
    if not settings.anthropic_api_key:
        log.warning("MB_LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is unset -> "
                    "falling back to StubLLM.")
        return _stub()
    from .anthropic_client import AnthropicLLM

    log.info("LLM provider: Anthropic (generation=%s, review=%s)",
             settings.generation_model, settings.review_model)
    return AnthropicLLM(api_key=settings.anthropic_api_key,
                        default_model=settings.generation_model)
