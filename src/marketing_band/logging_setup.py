"""Logging configuration. Uses rich when available for readable agent traces."""

from __future__ import annotations

import logging

_CONFIGURED = False


def setup_logging(level: int = logging.INFO) -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return
    try:
        from rich.logging import RichHandler

        handler: logging.Handler = RichHandler(
            rich_tracebacks=True, show_path=False, markup=True
        )
        fmt = "%(message)s"
    except Exception:  # pragma: no cover - rich is a hard dep but be defensive
        handler = logging.StreamHandler()
        fmt = "%(asctime)s %(levelname)-7s %(name)s | %(message)s"

    logging.basicConfig(level=level, format=fmt, handlers=[handler])
    # band SDK + http libs are chatty; keep them at WARNING.
    for noisy in ("httpx", "httpcore", "websockets", "band", "anthropic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
