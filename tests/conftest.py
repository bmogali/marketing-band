from __future__ import annotations

import pytest

from marketing_band import observability as obs
from marketing_band.config import BandMode, HumanMode, Settings
from marketing_band.models import Brief, Channel


@pytest.fixture(autouse=True)
def _isolate_tracing(monkeypatch):
    """Keep tests off Phoenix even if a local .env enables it, and reset the
    global tracer state so runs don't leak into one another."""
    monkeypatch.setenv("MB_TRACING", "none")
    obs._ENABLED = False
    obs._TRACER = None
    yield


@pytest.fixture
def settings(tmp_path) -> Settings:
    """Local, stub-LLM, auto-gates settings writing artifacts to a temp dir."""
    return Settings(
        BAND_MODE=BandMode.LOCAL,
        MB_LLM_PROVIDER="stub",  # deterministic + offline for tests
        MB_HUMAN_MODE=HumanMode.AUTO,
        MB_MAX_REVISIONS=3,
        MB_OUTPUT_DIR=str(tmp_path / "output"),
    )


@pytest.fixture
def brief() -> Brief:
    return Brief(
        intent="Launch our analytics assistant",
        product="InsightFlow",
        audience="product teams",
        goals=["signups"],
        channels=[Channel.EMAIL, Channel.TWITTER, Channel.LINKEDIN],
    )
