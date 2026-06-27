"""Agent observability.

Two complementary things live here:

1. **Per-interaction capture** — a context-local record of the LLM calls made
   while an agent handles one request (prompt, response, model, latency). The
   runtime attaches these to the reply event so the dashboard can show *exactly*
   what happened inside each interaction.

2. **Distributed tracing → Arize Phoenix** — optional OpenTelemetry spans using
   OpenInference semantic conventions (CHAIN → AGENT → LLM), exported to a local
   Phoenix instance. Enabled with ``MB_TRACING=phoenix``; a no-op otherwise, so
   nothing is required to run without it.
"""

from __future__ import annotations

import contextvars
import json
import time
from contextlib import contextmanager
from typing import Any, Iterator

from .logging_setup import get_logger

log = get_logger(__name__)

# Context-local list of LLM calls for the in-flight request (None = not capturing).
_llm_calls: contextvars.ContextVar[list[dict] | None] = contextvars.ContextVar(
    "mb_llm_calls", default=None)

_TRACER: Any = None
_ENABLED = False


# --------------------------------------------------------------------------- #
# Tracing setup
# --------------------------------------------------------------------------- #
def init_tracing(settings) -> bool:
    """Wire up Phoenix tracing if requested. Idempotent and never raises."""
    global _TRACER, _ENABLED
    if _ENABLED:
        return True
    if getattr(settings.tracing, "value", settings.tracing) != "phoenix":
        return False
    try:
        provider = _build_provider(settings.phoenix_endpoint)
        from opentelemetry import trace

        _TRACER = trace.get_tracer("marketing_band")
        _ENABLED = True
        log.info("Phoenix tracing enabled → %s", settings.phoenix_endpoint)
        return True
    except Exception as exc:  # pragma: no cover - depends on optional deps
        log.warning("Could not enable Phoenix tracing (%s). Install with "
                    "`pip install '.[phoenix]'` and run Phoenix.", exc)
        return False


def _build_provider(endpoint: str):
    # Prefer phoenix.otel.register (sets project + resource nicely)...
    try:  # pragma: no cover - exercised only when phoenix is installed
        from phoenix.otel import register

        return register(project_name="marketing-band", endpoint=endpoint,
                        auto_instrument=False)
    except Exception:
        pass
    # ...otherwise build a plain OTLP/HTTP pipeline to Phoenix.
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
        OTLPSpanExporter,
    )
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({
        "service.name": "marketing-band",
        "openinference.project.name": "marketing-band",
    }))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)
    return provider


def shutdown() -> None:  # pragma: no cover - flush on exit
    try:
        from opentelemetry import trace

        provider = trace.get_tracer_provider()
        if hasattr(provider, "force_flush"):
            provider.force_flush()
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# Per-interaction capture
# --------------------------------------------------------------------------- #
def start_capture() -> contextvars.Token:
    return _llm_calls.set([])


def take_calls(token: contextvars.Token) -> list[dict]:
    calls = _llm_calls.get() or []
    _llm_calls.reset(token)
    return list(calls)


def record_llm(call: dict) -> None:
    calls = _llm_calls.get()
    if calls is not None:
        calls.append(call)


# --------------------------------------------------------------------------- #
# Spans
# --------------------------------------------------------------------------- #
def _to_str(value: Any) -> str:
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, default=str, ensure_ascii=False)
    except Exception:
        return str(value)


class SpanHandle:
    """Lets callers attach an output to a span (or no-op when disabled)."""

    def __init__(self, span: Any) -> None:
        self._span = span

    def set_output(self, value: Any) -> None:
        if self._span is not None:
            self._span.set_attribute("output.value", _to_str(value))

    def set_attr(self, key: str, value: Any) -> None:
        if self._span is not None:
            self._span.set_attribute(key, value)


@contextmanager
def span(name: str, kind: str, inputs: Any = None,
         attrs: dict[str, Any] | None = None) -> Iterator[SpanHandle]:
    """Create an OpenInference span (CHAIN/AGENT/LLM/TOOL). No-op if disabled."""
    if not (_ENABLED and _TRACER):
        yield SpanHandle(None)
        return
    with _TRACER.start_as_current_span(name) as sp:
        sp.set_attribute("openinference.span.kind", kind)
        if inputs is not None:
            sp.set_attribute("input.value", _to_str(inputs))
        for k, v in (attrs or {}).items():
            sp.set_attribute(k, v)
        yield SpanHandle(sp)


@contextmanager
def llm_call(*, agent: str, model: str, system: str, user: str,
             intent: str | None = None) -> Iterator[dict]:
    """Wrap one LLM call: emit an LLM span *and* capture it for the dashboard.

    Yields a mutable dict; set ``record["output"]`` before exiting.
    """
    record: dict[str, Any] = {
        "type": "llm", "agent": agent, "intent": intent, "model": model,
        "system": system, "user": user, "output": None, "latency_ms": None,
    }
    start = time.perf_counter()
    with span(f"llm:{agent}", "LLM", inputs=user,
              attrs={"llm.model_name": model, "llm.system": system[:4000]}) as h:
        try:
            yield record
        finally:
            record["latency_ms"] = round((time.perf_counter() - start) * 1000, 1)
            h.set_output(record["output"])
            record_llm(record)
