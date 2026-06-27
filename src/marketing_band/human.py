"""Human-in-the-loop gates.

Gates pause the workflow for a human decision and resolve in one of three modes:

* ``auto``        -- resolve programmatically (CI/demo/unattended).
* ``interactive`` -- prompt on the terminal.
* ``api``         -- emit a ``decision_required`` event and await an external
                     decision posted through the HTTP/dashboard API.

Every decision is posted into the band room and recorded on the campaign.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from .band.runtime import BandRuntime
from .band.types import Event
from .config import HumanMode
from .logging_setup import get_logger
from .models import HumanDecision

log = get_logger(__name__)


@dataclass
class PendingDecision:
    campaign_id: str
    gate: str
    prompt: str
    options: list[str]
    future: "asyncio.Future[HumanDecision]" = field(
        default_factory=lambda: asyncio.get_event_loop().create_future()
    )


class HumanGateManager:
    """Coordinates human decisions across modes; thread-safe for the API path."""

    def __init__(self, mode: HumanMode) -> None:
        self.mode = mode
        self._pending: dict[str, PendingDecision] = {}

    @staticmethod
    def _key(campaign_id: str, gate: str) -> str:
        return f"{campaign_id}:{gate}"

    @property
    def pending(self) -> list[PendingDecision]:
        return list(self._pending.values())

    async def decide(
        self,
        *,
        runtime: BandRuntime,
        room_id: str,
        campaign_id: str,
        gate: str,
        prompt: str,
        options: list[str] | None = None,
        auto_decision: str = "approve",
        actor: str = "human:approver",
    ) -> HumanDecision:
        options = options or ["approve", "reject", "revise"]
        await runtime.system_message(
            room_id, f"⏸ Human gate '{gate}': {prompt}", campaign_id=campaign_id
        )

        if self.mode is HumanMode.AUTO:
            decision = HumanDecision(gate=gate, decision=auto_decision, actor="auto",
                                     note="auto-resolved")
        elif self.mode is HumanMode.INTERACTIVE:
            decision = await self._interactive(gate, prompt, options, actor)
        else:  # API
            decision = await self._via_api(runtime, campaign_id, gate, prompt, options)

        await runtime.human_message(
            room_id, decision.actor,
            f"Decision on '{gate}': {decision.decision}"
            + (f" — {decision.note}" if decision.note else ""),
            campaign_id=campaign_id,
        )
        runtime.emit(Event(type="decision", campaign_id=campaign_id, data={
            "gate": gate, "decision": decision.decision, "actor": decision.actor,
            "note": decision.note,
        }))
        return decision

    async def _interactive(self, gate: str, prompt: str, options: list[str],
                           actor: str) -> HumanDecision:
        loop = asyncio.get_event_loop()
        text = await loop.run_in_executor(
            None,
            lambda: input(f"\n[HUMAN GATE: {gate}] {prompt}\n  options {options}: "),
        )
        choice = text.strip().lower() or "approve"
        if choice not in options:
            choice = "approve"
        return HumanDecision(gate=gate, decision=choice, actor=actor)

    async def _via_api(self, runtime: BandRuntime, campaign_id: str, gate: str,
                       prompt: str, options: list[str]) -> HumanDecision:
        pending = PendingDecision(campaign_id=campaign_id, gate=gate, prompt=prompt,
                                  options=options)
        self._pending[self._key(campaign_id, gate)] = pending
        runtime.emit(Event(type="decision_required", campaign_id=campaign_id, data={
            "gate": gate, "prompt": prompt, "options": options,
        }))
        log.info("Awaiting human decision via API for gate %r (campaign %s)",
                 gate, campaign_id)
        return await pending.future

    def resolve(self, campaign_id: str, gate: str, decision: str,
                actor: str = "human:api", note: str = "") -> bool:
        """Called by the API to satisfy a pending gate. Returns True if matched."""
        key = self._key(campaign_id, gate)
        pending = self._pending.pop(key, None)
        if pending is None:
            return False
        if not pending.future.done():
            pending.future.set_result(
                HumanDecision(gate=gate, decision=decision, actor=actor, note=note)
            )
        return True
