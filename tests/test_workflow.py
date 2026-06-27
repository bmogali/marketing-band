from __future__ import annotations

import json
from pathlib import Path

import pytest

from marketing_band.config import Settings
from marketing_band.models import Brief, Channel, ReviewStatus, ReviewType, Stage
from marketing_band.orchestrator import CampaignOrchestrator


async def _run(settings: Settings, brief: Brief):
    orch = CampaignOrchestrator(settings=settings)
    state = await orch.run_campaign(brief)
    await orch.close()
    return orch, state


@pytest.mark.asyncio
async def test_end_to_end_publishes(settings, brief):
    orch, state = await _run(settings, brief)
    assert state.status == "published"
    assert state.stage is Stage.PUBLISHED
    assert state.deliverable is not None
    assert {c.channel for c in state.deliverable.channels} == set(brief.channels)


@pytest.mark.asyncio
async def test_rework_loop_runs_then_clears(settings, brief):
    _, state = await _run(settings, brief)
    # First revision is blocked by legal + claims, then v1 clears.
    assert len(state.revisions) == 1
    assert state.revisions[0].revision == 0
    assert set(state.revisions[0].triggered_by) == {ReviewType.LEGAL, ReviewType.CLAIMS}
    v1 = state.reviews_for_revision(1)
    assert v1 and all(r.status is ReviewStatus.APPROVED for r in v1)


@pytest.mark.asyncio
async def test_disclosures_attached_to_channels(settings, brief):
    _, state = await _run(settings, brief)
    for c in state.deliverable.channels:
        assert any("Results may vary" in d for d in c.disclosures)


@pytest.mark.asyncio
async def test_human_gates_recorded(settings, brief):
    _, state = await _run(settings, brief)
    gates = {d.gate for d in state.human_decisions}
    assert {"approve_strategy", "final_approval"} <= gates


@pytest.mark.asyncio
async def test_artifacts_persisted(settings, brief):
    orch, state = await _run(settings, brief)
    out = Path(settings.output_dir) / state.id
    assert (out / "campaign.json").exists()
    assert (out / "deliverables.md").exists()
    audit = json.loads((out / "audit.json").read_text())
    # Privileged actions were audited (e.g., the publish capability).
    assert any(e["capability"] == "publish" and e["allowed"] for e in audit)


@pytest.mark.asyncio
async def test_max_revisions_zero_escalates_to_human_override(brief, tmp_path):
    settings = Settings(BAND_MODE="local", MB_LLM_PROVIDER="stub",
                        MB_HUMAN_MODE="auto", MB_MAX_REVISIONS=0,
                        MB_OUTPUT_DIR=str(tmp_path))
    _, state = await _run(settings, brief)
    # With no revisions allowed, the blocking v0 escalates; auto-human overrides.
    assert any(d.gate == "rework_exhausted" and d.decision == "approve"
               for d in state.human_decisions)
    assert state.status == "published"
