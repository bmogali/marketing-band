"""Base class for expert agents.

An ``ExpertAgent`` is framework-neutral: it implements ``handle(ctx)`` against
the band interaction layer. The same class runs locally (in-process dispatch)
and, in cloud mode, is wrapped in a band ``SimpleAdapter`` and served as a live
band.ai agent. The ``framework`` attribute records which band adapter a given
agent maps to in cloud mode -- demonstrating band.ai's cross-framework mesh
(Anthropic, LangGraph, CrewAI, custom) collaborating in one room.
"""

from __future__ import annotations

import json
from typing import Any

from ..band.governance import Role
from ..band.memory import SharedMemory
from ..band.runtime import RequestContext
from ..band.types import Participant, ParticipantKind
from ..config import Settings
from ..llm.base import LLMClient
from ..logging_setup import get_logger

log = get_logger(__name__)


# --------------------------------------------------------------------------- #
# Coercion helpers — local models (e.g. llama3.1) return looser JSON shapes
# than Claude, so we normalise everything into the types our models expect.
# --------------------------------------------------------------------------- #
def as_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return "; ".join(as_str(v) for v in value if v is not None)
    if isinstance(value, dict):
        return "; ".join(f"{k}: {as_str(v)}" for k, v in value.items())
    return str(value)


def as_opt_str(value: Any) -> str | None:
    if value is None or value == "":
        return None
    return as_str(value)


def as_list_str(value: Any) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [as_str(v) for v in value.values()]
    if isinstance(value, (list, tuple)):
        out: list[str] = []
        for item in value:
            if isinstance(item, dict):
                # e.g. {"message": "..."} or {"text": "..."}
                out.append(as_str(item.get("text") or item.get("message") or item))
            else:
                out.append(as_str(item))
        return [s for s in out if s]
    return [as_str(value)]


def as_float(value: Any, default: float = 1.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class ExpertAgent:
    # Subclasses set these.
    handle: str = "agent"
    display_name: str = "Agent"
    role: Role = Role.STRATEGIST
    description: str = ""
    framework: str = "custom"        # band adapter family for cloud mode
    system_prompt: str = "You are a helpful expert."
    uses_review_model: bool = False  # reviewers use the faster model

    def __init__(self, llm: LLMClient, settings: Settings) -> None:
        self.llm = llm
        self.settings = settings
        self.band_key = self.handle
        self.model = settings.review_model if self.uses_review_model \
            else settings.generation_model

    # --- band identity ---
    @property
    def participant(self) -> Participant:
        return Participant(
            handle=self.handle,
            display_name=self.display_name,
            kind=ParticipantKind.AGENT,
            role=self.role.value,
            description=self.description,
        )

    # --- prompt helpers ---
    @staticmethod
    def _prompt(intent: str, revision: int, subject: str, body: str,
                channel: str | None = None) -> str:
        header = f"INTENT: {intent}\nREVISION: {revision}\nSUBJECT: {subject}"
        if channel:
            header += f"\nCHANNEL: {channel}"
        return f"{header}\n\n{body}"

    async def _json(self, *, user: str, system: str | None = None) -> dict[str, Any]:
        from .. import observability as obs

        sys = system or self.system_prompt
        model = getattr(self.llm, "model_name", None) or self.model
        with obs.llm_call(agent=self.handle, model=model, system=sys, user=user) as rec:
            out = await self.llm.complete_json(
                system=sys, user=user, model=self.model,
                max_tokens=self.settings.max_tokens,
            )
            rec["output"] = out
        return out

    # --- entry point (overridden by subclasses) ---
    async def act(self, ctx: RequestContext) -> tuple[str, dict[str, Any]]:
        raise NotImplementedError

    # --- cloud entry point: serve a request that arrived over band ---
    async def run_on_band(self, *, intent: str | None, payload: dict[str, Any],
                          text: str) -> tuple[str, dict[str, Any]]:
        from ..band.governance import Principal
        from ..band.runtime import BandRuntime

        rt = BandRuntime()
        rt.memory.seed_from_knowledge()
        room = await rt.create_room(f"band-session:{self.handle}")
        ctx = RequestContext(
            runtime=rt,
            room_id=room.id,
            campaign_id=payload.get("campaign_id", "band"),
            sender="peer",
            principal=Principal.for_role(f"agent:{self.handle}", self.role),
            intent=intent or "",
            payload=payload,
        )
        return await self.act(ctx)
