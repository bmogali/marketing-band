"""Central configuration, loaded from environment / .env with safe defaults."""

from __future__ import annotations

from enum import Enum
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class BandMode(str, Enum):
    LOCAL = "local"
    CLOUD = "cloud"


class HumanMode(str, Enum):
    AUTO = "auto"          # gates auto-resolve (CI / demo / unattended runs)
    INTERACTIVE = "interactive"  # prompt on the terminal
    API = "api"            # gates resolved via the HTTP/dashboard API


class LLMProvider(str, Enum):
    OLLAMA = "ollama"        # local models via Ollama (default)
    ANTHROPIC = "anthropic"  # Claude API
    STUB = "stub"            # deterministic offline stand-in


class Tracing(str, Enum):
    NONE = "none"            # no distributed tracing
    PHOENIX = "phoenix"      # export OpenTelemetry spans to Arize Phoenix


# Repo root = three parents up from this file (src/marketing_band/config.py).
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="",
        extra="ignore",
        case_sensitive=False,
    )

    # --- band.ai interaction layer ---
    band_mode: BandMode = Field(default=BandMode.LOCAL, alias="BAND_MODE")
    band_ws_url: str = Field(
        default="wss://app.band.ai/api/v1/socket/websocket", alias="BAND_WS_URL"
    )
    band_rest_url: str = Field(default="https://app.band.ai", alias="BAND_REST_URL")
    agent_config_path: Path = Field(
        default=REPO_ROOT / "agent_config.yaml", alias="BAND_AGENT_CONFIG"
    )

    # --- LLM ---
    llm_provider: LLMProvider = Field(default=LLMProvider.OLLAMA,
                                      alias="MB_LLM_PROVIDER")
    # Ollama (local) — the default provider.
    ollama_base_url: str = Field(default="http://localhost:11434",
                                 alias="MB_OLLAMA_BASE_URL")
    ollama_model: str = Field(default="llama3.1:8b", alias="MB_OLLAMA_MODEL")
    # Anthropic (only used when MB_LLM_PROVIDER=anthropic).
    anthropic_api_key: str | None = Field(default=None, alias="ANTHROPIC_API_KEY")
    generation_model: str = Field(
        default="claude-opus-4-8", alias="MB_GENERATION_MODEL"
    )
    review_model: str = Field(default="claude-sonnet-4-6", alias="MB_REVIEW_MODEL")
    max_tokens: int = Field(default=4096, alias="MB_MAX_TOKENS")

    # --- Workflow ---
    max_revisions: int = Field(default=3, alias="MB_MAX_REVISIONS")
    human_mode: HumanMode = Field(default=HumanMode.AUTO, alias="MB_HUMAN_MODE")

    # --- Observability (Arize Phoenix via OpenTelemetry) ---
    tracing: Tracing = Field(default=Tracing.NONE, alias="MB_TRACING")
    phoenix_endpoint: str = Field(
        default="http://localhost:6006/v1/traces",
        alias="PHOENIX_COLLECTOR_ENDPOINT")

    # --- Output ---
    output_dir: Path = Field(default=REPO_ROOT / "output", alias="MB_OUTPUT_DIR")

    @property
    def use_real_llm(self) -> bool:
        return self.llm_provider is not LLMProvider.STUB

    @property
    def llm_label(self) -> str:
        if self.llm_provider is LLMProvider.OLLAMA:
            return f"Ollama ({self.ollama_model})"
        if self.llm_provider is LLMProvider.ANTHROPIC:
            return f"Anthropic ({self.generation_model})"
        return "StubLLM"


_settings: Settings | None = None


def get_settings() -> Settings:
    """Process-wide singleton so config is read once."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings() -> None:
    """Test helper: drop the cached settings so env changes take effect."""
    global _settings
    _settings = None
