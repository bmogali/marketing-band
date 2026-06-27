from __future__ import annotations

import pytest

from marketing_band import observability as obs
from marketing_band.config import Settings


def test_capture_records_llm_calls():
    token = obs.start_capture()
    with obs.llm_call(agent="copywriter", model="llama3.1:8b",
                      system="sys", user="hi") as rec:
        rec["output"] = {"headline": "x"}
    calls = obs.take_calls(token)
    assert len(calls) == 1
    assert calls[0]["agent"] == "copywriter"
    assert calls[0]["output"] == {"headline": "x"}
    assert calls[0]["latency_ms"] is not None


def test_record_outside_capture_is_noop():
    # No active capture -> record_llm silently does nothing.
    obs.record_llm({"type": "llm"})  # should not raise


def test_span_is_noop_when_tracing_disabled():
    with obs.span("x", "AGENT", inputs={"a": 1}) as h:
        h.set_output({"b": 2})  # must not raise even though tracing is off


def test_init_tracing_returns_false_when_disabled():
    assert obs.init_tracing(Settings(MB_TRACING="none")) is False


@pytest.mark.asyncio
async def test_interactions_captured_end_to_end(settings, brief):
    from marketing_band.orchestrator import CampaignOrchestrator

    orch = CampaignOrchestrator(settings=settings)
    await orch.run_campaign(brief)
    ix = orch.runtime.interactions
    await orch.close()

    assert ix, "expected interaction records"
    by_recipient = {i["recipient"] for i in ix}
    assert {"strategist", "copywriter", "legal_counsel"} <= by_recipient
    # Each interaction has request + reply payloads and the agent's LLM call(s).
    strat = next(i for i in ix if i["recipient"] == "strategist")
    assert strat["request_payload"] and strat["reply_payload"]
    assert strat["llm_calls"] and strat["llm_calls"][0]["model"]
