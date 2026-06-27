"""Core band.ai-style value types: participants, messages, rooms, events."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def _uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ParticipantKind(str, Enum):
    AGENT = "agent"
    HUMAN = "human"
    SYSTEM = "system"


class MessageKind(str, Enum):
    REQUEST = "request"     # a delegated task / @mention asking for work
    REPLY = "reply"         # the response to a request
    SYSTEM = "system"       # lifecycle / stage transitions
    HUMAN = "human"         # a human message or decision
    BROADCAST = "broadcast"  # informational, no specific recipient


@dataclass(frozen=True)
class Participant:
    """An agent or human in the mesh. ``handle`` is the @mention name."""

    handle: str
    display_name: str
    kind: ParticipantKind
    role: str
    description: str = ""

    @property
    def mention(self) -> str:
        return f"@{self.handle}"


@dataclass
class Message:
    room_id: str
    sender: str            # participant handle
    kind: MessageKind
    content: str           # human-readable, what shows in the room feed
    mentions: list[str] = field(default_factory=list)
    intent: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: _uid("msg"))
    created_at: datetime = field(default_factory=_now)

    def format_for_feed(self) -> str:
        who = self.sender
        tail = f" -> {', '.join('@'+m for m in self.mentions)}" if self.mentions else ""
        return f"[{self.kind.value}] {who}{tail}: {self.content}"


@dataclass
class Reply:
    """The structured result of a request to an agent."""

    message: Message
    payload: dict[str, Any]

    @property
    def content(self) -> str:
        return self.message.content


@dataclass
class Room:
    name: str
    purpose: str = ""
    id: str = field(default_factory=lambda: _uid("room"))
    participants: dict[str, Participant] = field(default_factory=dict)
    messages: list[Message] = field(default_factory=list)
    created_at: datetime = field(default_factory=_now)

    def add(self, p: Participant) -> None:
        self.participants[p.handle] = p


@dataclass
class Event:
    """A real-time event for the dashboard / websocket subscribers."""

    type: str  # message | stage | memory | decision | audit | task
    data: dict[str, Any]
    campaign_id: str | None = None
    id: str = field(default_factory=lambda: _uid("evt"))
    created_at: datetime = field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "campaign_id": self.campaign_id,
            "created_at": self.created_at.isoformat(),
            "data": self.data,
        }
