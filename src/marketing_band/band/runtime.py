"""The BandRuntime: rooms, @mention routing, request/reply dispatch, shared
memory, governance enforcement, and a real-time event stream.

``LocalBandRuntime`` is a faithful in-process implementation. The cloud backend
(:mod:`marketing_band.band.cloud`) subclasses it and overrides the ``_mirror_*``
hooks to project the same activity onto the real band.ai platform.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Protocol

from .. import observability as obs
from ..logging_setup import get_logger
from .governance import Capability, PolicyEngine, Principal, Role
from .memory import SharedMemory
from .types import (
    Event,
    Message,
    MessageKind,
    Participant,
    Reply,
    Room,
    _uid,
)

log = get_logger(__name__)

EventCallback = Callable[[Event], Any]

# Which capability a given intent requires of the acting agent.
INTENT_CAPABILITY: dict[str, Capability] = {
    "strategy": Capability.STRATEGY_WRITE,
    "generate_content": Capability.CONTENT_WRITE,
    "review_brand": Capability.REVIEW_BRAND,
    "review_legal": Capability.REVIEW_LEGAL,
    "review_claims": Capability.REVIEW_CLAIMS,
    "adapt_channels": Capability.CHANNEL_ADAPT,
    "publish": Capability.PUBLISH,
}


@dataclass
class RequestContext:
    """Everything an agent needs to do its job, handed to it per request."""

    runtime: "BandRuntime"
    room_id: str
    campaign_id: str
    sender: str
    principal: Principal
    intent: str
    payload: dict[str, Any]

    @property
    def memory(self) -> SharedMemory:
        return self.runtime.memory

    def emit(self, type_: str, data: dict[str, Any]) -> None:
        self.runtime.emit(Event(type=type_, data=data, campaign_id=self.campaign_id))

    def remember(self, scope: str, key: str, content: str,
                 metadata: dict[str, Any] | None = None) -> None:
        """Write to shared memory (capability-checked + audited + mirrored)."""
        self.runtime.policy.enforce(
            self.principal, Capability.MEMORY_WRITE, action=f"memory.store:{scope}",
            detail=key,
        )
        entry = self.runtime.memory.store(scope, key, content, metadata)
        self.runtime._mirror_memory(entry)
        self.emit("memory", {"scope": scope, "key": key})


class AgentHandler(Protocol):
    participant: Participant
    role: Role

    def act(self, ctx: RequestContext) -> Awaitable[tuple[str, dict[str, Any]]]: ...


class BandRuntime:
    """In-process implementation of the band.ai interaction layer."""

    backend = "local"

    def __init__(self, policy: PolicyEngine | None = None,
                 memory: SharedMemory | None = None) -> None:
        self.policy = policy or PolicyEngine()
        self.memory = memory or SharedMemory()
        self.rooms: dict[str, Room] = {}
        self._agents: dict[str, AgentHandler] = {}
        self._subscribers: list[EventCallback] = []
        self.events: list[Event] = []
        self.interactions: list[dict[str, Any]] = []

    # --- lifecycle ---
    async def start(self) -> None:  # overridden by cloud backend
        return None

    async def stop(self) -> None:
        return None

    # --- events ---
    def subscribe(self, cb: EventCallback) -> None:
        self._subscribers.append(cb)

    def emit(self, event: Event) -> None:
        self.events.append(event)
        for cb in list(self._subscribers):
            try:
                cb(event)
            except Exception:  # pragma: no cover - never let a subscriber break flow
                log.exception("event subscriber failed")

    # --- rooms & participants ---
    async def create_room(self, name: str, purpose: str = "",
                          campaign_id: str | None = None) -> Room:
        room = Room(name=name, purpose=purpose)
        self.rooms[room.id] = room
        await self._mirror_room(room)
        self.emit(Event(type="stage", data={"event": "room_created", "room": name},
                        campaign_id=campaign_id))
        return room

    async def add_participant(self, room_id: str, participant: Participant) -> None:
        self.rooms[room_id].add(participant)
        await self._mirror_participant(room_id, participant)
        self.emit(Event(type="participant",
                        data={"handle": participant.handle,
                              "role": participant.role,
                              "kind": participant.kind.value}))

    def register_agent(self, agent: AgentHandler) -> None:
        self._agents[agent.participant.handle] = agent

    # --- messaging ---
    async def post(self, message: Message, campaign_id: str | None = None,
                   extra: dict[str, Any] | None = None) -> Message:
        room = self.rooms[message.room_id]
        room.messages.append(message)
        await self._mirror_message(message)
        data = {
            "id": message.id,
            "sender": message.sender,
            "kind": message.kind.value,
            "mentions": message.mentions,
            "intent": message.intent,
            "content": message.content,
            "feed": message.format_for_feed(),
            "payload": message.payload,
        }
        if extra:
            data.update(extra)
        self.emit(Event(type="message", data=data, campaign_id=campaign_id))
        return message

    async def request(
        self,
        *,
        room_id: str,
        campaign_id: str,
        sender: str,
        sender_principal: Principal,
        recipient: str,
        intent: str,
        content: str,
        payload: dict[str, Any] | None = None,
    ) -> Reply:
        """Delegate a task to an agent via an @mention and await its reply.

        This is the band.ai routing primitive: the request is posted to the room
        (visible + audited), routed to the @mentioned agent, executed under a
        *delegated* principal, and the reply is posted back.
        """

        payload = payload or {}
        agent = self._agents.get(recipient)
        if agent is None:
            raise KeyError(f"No agent registered for @{recipient}")

        # Post the request message (visible in the room feed).
        req_msg = await self.post(Message(
            room_id=room_id, sender=sender, kind=MessageKind.REQUEST,
            content=content, mentions=[recipient], intent=intent, payload=payload,
        ), campaign_id=campaign_id)

        # Delegate authority: effective caps = recipient role ∩ sender's caps.
        delegated = sender_principal.delegate(
            to_id=f"agent:{recipient}", to_role=agent.role,
        )

        # Capability check for the work being requested.
        cap = INTENT_CAPABILITY.get(intent)
        if cap is not None:
            self.policy.enforce(delegated, cap, action=f"intent:{intent}",
                                detail=f"delegated_by={sender}")

        ctx = RequestContext(
            runtime=self, room_id=room_id, campaign_id=campaign_id, sender=sender,
            principal=delegated, intent=intent, payload=payload,
        )

        # Capture the agent's LLM calls + emit an OpenInference AGENT span.
        token = obs.start_capture()
        with obs.span(f"{recipient}:{intent}", "AGENT", inputs=payload,
                      attrs={"agent.handle": recipient, "agent.role": agent.role.value,
                             "intent": intent}) as agent_span:
            reply_content, reply_payload = await agent.act(ctx)
            agent_span.set_output(reply_payload)
        llm_calls = obs.take_calls(token)

        # Record the full interaction for observability + the dashboard.
        interaction = {
            "id": _uid("ix"),
            "request_id": req_msg.id,
            "sender": sender,
            "recipient": recipient,
            "intent": intent,
            "request_payload": payload,
            "reply_content": reply_content,
            "reply_payload": reply_payload,
            "llm_calls": llm_calls,
        }
        self.interactions.append(interaction)

        reply_msg = await self.post(Message(
            room_id=room_id, sender=recipient, kind=MessageKind.REPLY,
            content=reply_content, mentions=[sender], intent=intent,
            payload=reply_payload,
        ), campaign_id=campaign_id, extra={"llm_calls": llm_calls,
                                           "interaction_id": interaction["id"]})
        return Reply(message=reply_msg, payload=reply_payload)

    async def system_message(self, room_id: str, content: str,
                             campaign_id: str | None = None) -> None:
        await self.post(Message(room_id=room_id, sender="system",
                                kind=MessageKind.SYSTEM, content=content),
                        campaign_id=campaign_id)

    async def human_message(self, room_id: str, sender: str, content: str,
                            campaign_id: str | None = None) -> None:
        await self.post(Message(room_id=room_id, sender=sender,
                                kind=MessageKind.HUMAN, content=content),
                        campaign_id=campaign_id)

    # --- cloud mirror hooks (no-ops locally) ---
    async def _mirror_room(self, room: Room) -> None: ...
    async def _mirror_participant(self, room_id: str, p: Participant) -> None: ...
    async def _mirror_message(self, message: Message) -> None: ...
    def _mirror_memory(self, entry: Any) -> None: ...


# Public alias for the concrete local backend.
LocalBandRuntime = BandRuntime
