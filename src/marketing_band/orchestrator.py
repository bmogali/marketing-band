"""Campaign orchestrator: drives the brief through the expert-agent mesh.

Flow:
    intake → strategy → [human: approve strategy]
           → REWORK LOOP { generate → brand + legal + claims (concurrent) }
           → channel adaptation → [human: final approval] → publish

The rework loop re-runs generation with accumulated reviewer feedback whenever a
gate raises a blocking issue, up to ``max_revisions``; if still blocked it
escalates to a human. All coordination happens over band rooms with shared
memory, delegated permissions, and a full audit trail.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from . import observability as obs
from .agents.registry import build_agents
from .band.factory import build_runtime
from .band.governance import Principal, Role
from .band.runtime import BandRuntime
from .band.types import Event
from .config import Settings, get_settings
from .human import HumanGateManager
from .llm.base import LLMClient
from .llm.factory import build_llm
from .logging_setup import get_logger
from .models import (
    Brief,
    CampaignState,
    Channel,
    ContentDraft,
    Deliverable,
    Issue,
    ReviewStatus,
    ReviewType,
    ReviewVerdict,
    RevisionRecord,
    Stage,
    StrategyBrief,
)

log = get_logger(__name__)

ORCHESTRATOR_HANDLE = "campaign_manager"


class CampaignOrchestrator:
    def __init__(
        self,
        settings: Settings | None = None,
        *,
        llm: LLMClient | None = None,
        runtime: BandRuntime | None = None,
        human: HumanGateManager | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        obs.init_tracing(self.settings)
        self.llm = llm or build_llm(self.settings)
        self.runtime = runtime or build_runtime(self.settings)
        self.human = human or HumanGateManager(self.settings.human_mode)
        self.agents = build_agents(self.llm, self.settings)
        for agent in self.agents.values():
            self.runtime.register_agent(agent)

        # Root authority is the human; the orchestrator carries the human's token.
        self.human_principal = Principal.root_human("human:approver")
        self.principal = self.human_principal.delegate(
            f"agent:{ORCHESTRATOR_HANDLE}", Role.ORCHESTRATOR
        )
        self._started = False

    # ------------------------------------------------------------------ #
    async def _ensure_started(self) -> None:
        if not self._started:
            await self.runtime.start()
            self._started = True

    async def close(self) -> None:
        await self.runtime.stop()

    async def _request(self, state: CampaignState, recipient: str, intent: str,
                       content: str, payload: dict[str, Any]) -> dict[str, Any]:
        reply = await self.runtime.request(
            room_id=state.room_id,  # type: ignore[arg-type]
            campaign_id=state.id,
            sender=ORCHESTRATOR_HANDLE,
            sender_principal=self.principal,
            recipient=recipient,
            intent=intent,
            content=content,
            payload=payload,
        )
        return reply.payload

    def _set_stage(self, state: CampaignState, stage: Stage) -> None:
        state.stage = stage
        state.touch()
        self.runtime.emit(Event(type="stage", campaign_id=state.id,
                                data={"stage": stage.value}))

    # ------------------------------------------------------------------ #
    async def run_campaign(self, brief: Brief,
                           state: CampaignState | None = None) -> CampaignState:
        await self._ensure_started()

        # Fresh, seeded shared memory per campaign run.
        self.runtime.memory.seed_from_knowledge(brand_id=brief.brand_id)
        state = state or CampaignState(brief=brief)
        subject = brief.product or brief.intent

        room = await self.runtime.create_room(
            name=f"Campaign: {subject[:48]}",
            purpose="Marketing content production",
            campaign_id=state.id,
        )
        state.room_id = room.id

        # Everyone joins the room (humans + agents).
        from .band.types import Participant, ParticipantKind

        await self.runtime.add_participant(room.id, Participant(
            handle="approver", display_name="Marketing Approver",
            kind=ParticipantKind.HUMAN, role="human_principal"))
        await self.runtime.add_participant(room.id, Participant(
            handle=ORCHESTRATOR_HANDLE, display_name="Campaign Manager",
            kind=ParticipantKind.AGENT, role=Role.ORCHESTRATOR.value))
        for agent in self.agents.values():
            await self.runtime.add_participant(room.id, agent.participant)

        await self.runtime.system_message(
            room.id, f"🚀 New campaign for: {subject}. Channels: "
            f"{', '.join(c.value for c in brief.channels)}.", campaign_id=state.id)

        try:
            with obs.span(f"campaign:{subject[:40]}", "CHAIN",
                          inputs=brief.model_dump(mode="json"),
                          attrs={"campaign.id": state.id}) as camp_span:
                await self._stage_strategy(state, subject)
                if state.status != "running":
                    return self._finish(state)

                approved_draft = await self._rework_loop(state, subject)
                if state.status != "running":
                    return self._finish(state)

                await self._stage_channels_and_publish(state, approved_draft, subject)
                camp_span.set_output({"status": state.status,
                                      "stage": state.stage.value})
        except Exception as exc:  # pragma: no cover - defensive
            log.exception("Campaign failed")
            state.status = "failed"
            self._set_stage(state, Stage.REJECTED)
            await self.runtime.system_message(
                room.id, f"❌ Campaign failed: {exc}", campaign_id=state.id)

        return self._finish(state)

    # ------------------------------------------------------------------ #
    async def _stage_strategy(self, state: CampaignState, subject: str) -> None:
        self._set_stage(state, Stage.STRATEGY)
        payload = await self._request(
            state, "strategist", "strategy",
            "Please turn this brief into a creative strategy.",
            {"brief": state.brief.model_dump(mode="json")})
        state.strategy = StrategyBrief.model_validate(payload["strategy"])

        decision = await self.human.decide(
            runtime=self.runtime, room_id=state.room_id, campaign_id=state.id,
            gate="approve_strategy",
            prompt=f"Approve strategy? Positioning: {state.strategy.positioning[:120]}",
            auto_decision="approve")
        state.human_decisions.append(decision)
        if decision.decision == "reject":
            state.status = "rejected"
            self._set_stage(state, Stage.REJECTED)

    async def _rework_loop(self, state: CampaignState, subject: str) -> ContentDraft | None:
        accumulated_feedback: list[Issue] = []
        draft: ContentDraft | None = None
        max_rev = self.settings.max_revisions

        for revision in range(max_rev + 1):
            self._set_stage(state, Stage.GENERATION)
            gen_payload = await self._request(
                state, "copywriter", "generate_content",
                f"{'Revise' if revision else 'Draft'} content (v{revision}).",
                {
                    "strategy": state.strategy.model_dump(mode="json"),  # type: ignore[union-attr]
                    "revision": revision,
                    "subject": subject,
                    "feedback": [i.model_dump(mode="json") for i in accumulated_feedback],
                })
            draft = ContentDraft.model_validate(gen_payload["draft"])
            state.draft = draft

            verdicts = await self._run_reviews(state, draft, subject)
            state.reviews.extend(verdicts)

            blocking = [i for v in verdicts for i in v.blocking_issues]
            rejected = any(v.status is ReviewStatus.REJECTED for v in verdicts)

            if not blocking and not rejected:
                await self.runtime.system_message(
                    state.room_id, f"✅ Content v{revision} cleared all gates.",
                    campaign_id=state.id)
                return draft

            triggered = sorted({v.review_type for v in verdicts if v.blocking_issues
                                or v.status is ReviewStatus.REJECTED},
                               key=lambda t: t.value)
            state.revisions.append(RevisionRecord(
                revision=revision, triggered_by=list(triggered), feedback=blocking))
            accumulated_feedback = blocking

            await self.runtime.system_message(
                state.room_id,
                f"🔁 Rework v{revision} → v{revision + 1}: {len(blocking)} blocking "
                f"issue(s) from {', '.join(t.value for t in triggered)}.",
                campaign_id=state.id)

            if revision >= max_rev:
                # Escalate: humans decide whether to override and ship, or reject.
                decision = await self.human.decide(
                    runtime=self.runtime, room_id=state.room_id, campaign_id=state.id,
                    gate="rework_exhausted",
                    prompt=f"Max revisions reached with {len(blocking)} blocking "
                           "issue(s). Override and proceed, or reject?",
                    options=["approve", "reject"], auto_decision="approve")
                state.human_decisions.append(decision)
                if decision.decision == "approve":
                    await self.runtime.system_message(
                        state.room_id, "⚠ Human override: proceeding despite open "
                        "issues.", campaign_id=state.id)
                    return draft
                state.status = "rejected"
                self._set_stage(state, Stage.REJECTED)
                return None
        return draft

    async def _run_reviews(self, state: CampaignState, draft: ContentDraft,
                           subject: str) -> list[ReviewVerdict]:
        gates = [
            ("brand_guardian", "review_brand", Stage.BRAND_REVIEW),
            ("legal_counsel", "review_legal", Stage.LEGAL_REVIEW),
            ("claims_auditor", "review_claims", Stage.CLAIMS_REVIEW),
        ]
        self._set_stage(state, Stage.BRAND_REVIEW)
        payload = {"draft": draft.model_dump(mode="json"), "subject": subject}

        async def run_gate(recipient: str, intent: str) -> ReviewVerdict:
            res = await self._request(
                state, recipient, intent, f"Review content v{draft.revision}.", payload)
            return ReviewVerdict.model_validate(res["verdict"])

        results = await asyncio.gather(
            *(run_gate(r, i) for r, i, _ in gates))
        return list(results)

    async def _stage_channels_and_publish(self, state: CampaignState,
                                          draft: ContentDraft | None,
                                          subject: str) -> None:
        if draft is None:
            return
        self._set_stage(state, Stage.CHANNEL_ADAPTATION)
        disclosures = self._collect_disclosures(state)
        channels = [c.value for c in state.brief.channels]
        base_payload = {
            "draft": draft.model_dump(mode="json"),
            "channels": channels,
            "disclosures": disclosures,
            "subject": subject,
        }
        adapt = await self._request(
            state, "channel_publisher", "adapt_channels",
            "Adapt the approved content for all channels.", base_payload)
        state.deliverable = Deliverable.model_validate(adapt["deliverable"])

        # Final human gate on the actual channel outputs.
        self._set_stage(state, Stage.HUMAN_APPROVAL)
        decision = await self.human.decide(
            runtime=self.runtime, room_id=state.room_id, campaign_id=state.id,
            gate="final_approval",
            prompt=f"Approve {len(channels)} channel asset(s) for publishing?",
            auto_decision="approve")
        state.human_decisions.append(decision)
        if decision.decision == "reject":
            state.status = "rejected"
            self._set_stage(state, Stage.REJECTED)
            return

        # Publish (requires PUBLISH capability — enforced on the publisher).
        published = await self._request(
            state, "channel_publisher", "publish",
            "Publish the approved assets.", base_payload)
        state.deliverable = Deliverable.model_validate(published["deliverable"])
        state.deliverable.approved_by = decision.actor
        state.status = "published"
        self._set_stage(state, Stage.PUBLISHED)
        await self.runtime.system_message(
            state.room_id, "📤 Published to: " + ", ".join(channels),
            campaign_id=state.id)

    @staticmethod
    def _collect_disclosures(state: CampaignState) -> list[str]:
        seen: dict[str, None] = {}
        latest = state.draft.revision if state.draft else 0
        for v in state.reviews:
            if v.review_type in (ReviewType.CLAIMS, ReviewType.LEGAL) \
                    and v.reviewed_revision == latest:
                for d in v.required_disclosures:
                    seen.setdefault(d, None)
        return list(seen.keys())

    # ------------------------------------------------------------------ #
    def _finish(self, state: CampaignState) -> CampaignState:
        state.touch()
        self._persist(state)
        self.runtime.emit(Event(type="stage", campaign_id=state.id,
                                data={"event": "campaign_complete",
                                      "status": state.status}))
        return state

    def _persist(self, state: CampaignState) -> None:
        out = Path(self.settings.output_dir) / state.id
        out.mkdir(parents=True, exist_ok=True)
        (out / "campaign.json").write_text(
            state.model_dump_json(indent=2), encoding="utf-8")
        (out / "audit.json").write_text(
            json.dumps(self.runtime.policy.audit.to_list(), indent=2), encoding="utf-8")
        (out / "memory.json").write_text(
            json.dumps(self.runtime.memory.snapshot(), indent=2, default=str),
            encoding="utf-8")
        (out / "interactions.json").write_text(
            json.dumps(self.runtime.interactions, indent=2, default=str),
            encoding="utf-8")
        if state.deliverable:
            lines = [f"# Deliverables — {state.brief.product or state.brief.intent}\n"]
            for c in state.deliverable.channels:
                lines.append(f"\n## {c.channel.value}  "
                             f"({c.character_count} chars"
                             f"{'' if c.within_limit else ', OVER LIMIT'})\n")
                if c.headline:
                    lines.append(f"**{c.headline}**\n")
                lines.append(c.body + "\n")
                if c.call_to_action:
                    lines.append(f"\n_CTA: {c.call_to_action}_\n")
                if c.hashtags:
                    lines.append(" ".join(c.hashtags) + "\n")
                if c.disclosures:
                    lines.append("\n> Disclosures: " + " ".join(c.disclosures) + "\n")
            (out / "deliverables.md").write_text("".join(lines), encoding="utf-8")
        log.info("Campaign %s artifacts written to %s", state.id, out)
