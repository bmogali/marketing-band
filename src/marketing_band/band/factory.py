"""Builds the configured BandRuntime backend."""

from __future__ import annotations

from ..config import BandMode, Settings, get_settings
from .runtime import BandRuntime


def build_runtime(settings: Settings | None = None) -> BandRuntime:
    settings = settings or get_settings()
    if settings.band_mode is BandMode.CLOUD:
        from .cloud import CloudBandRuntime

        return CloudBandRuntime(settings=settings)
    return BandRuntime()
