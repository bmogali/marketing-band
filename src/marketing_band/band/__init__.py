"""The band.ai interaction layer.

This package models band.ai's core concepts -- agents/contacts, chat rooms with
@mention routing, shared memory, participants, an audit trail, and a real-time
event stream -- behind a single ``BandRuntime`` interface with two backends:

* ``LocalBandRuntime``  -- a faithful in-process simulation (no account/network).
* ``CloudBandRuntime``  -- runs the expert agents as REAL band.ai agents using
  the official ``band`` SDK (``Agent.create(...).run()``).

Expert agents are written once against this interface and run unchanged on both.
"""

from __future__ import annotations

from .factory import build_runtime
from .governance import (
    Capability,
    PermissionDenied,
    PolicyEngine,
    Principal,
    Role,
)
from .memory import SharedMemory
from .runtime import BandRuntime, LocalBandRuntime, RequestContext
from .types import Event, Message, MessageKind, Participant, ParticipantKind, Reply, Room

__all__ = [
    "build_runtime",
    "BandRuntime",
    "LocalBandRuntime",
    "RequestContext",
    "SharedMemory",
    "Capability",
    "Role",
    "Principal",
    "PolicyEngine",
    "PermissionDenied",
    "Event",
    "Message",
    "MessageKind",
    "Participant",
    "ParticipantKind",
    "Reply",
    "Room",
]
