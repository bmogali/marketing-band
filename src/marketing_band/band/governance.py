"""Governance: roles, capabilities, delegated permissions, and an audit trail.

This mirrors band.ai's promise that "human permissions and security tokens
traverse from agent to agent" -- if a human delegates to the orchestrator, and
the orchestrator delegates to a reviewer, the reviewer's effective authority is
the *intersection* of its role and what was delegated. Every privileged action
is checked against the actor's effective capabilities and recorded.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Capability(str, Enum):
    ORCHESTRATE = "orchestrate"
    STRATEGY_WRITE = "strategy.write"
    CONTENT_WRITE = "content.write"
    REVIEW_BRAND = "review.brand"
    REVIEW_LEGAL = "review.legal"
    REVIEW_CLAIMS = "review.claims"
    CHANNEL_ADAPT = "channel.adapt"
    PUBLISH = "publish"
    MEMORY_WRITE = "memory.write"
    HUMAN_APPROVE = "human.approve"


class Role(str, Enum):
    HUMAN_PRINCIPAL = "human_principal"
    ORCHESTRATOR = "orchestrator"
    STRATEGIST = "strategist"
    COPYWRITER = "copywriter"
    BRAND_REVIEWER = "brand_reviewer"
    LEGAL_REVIEWER = "legal_reviewer"
    CLAIMS_REVIEWER = "claims_reviewer"
    PUBLISHER = "publisher"


# What each role is *capable* of by default.
ROLE_CAPABILITIES: dict[Role, set[Capability]] = {
    Role.HUMAN_PRINCIPAL: set(Capability),  # the human can do anything (root authority)
    Role.ORCHESTRATOR: {
        Capability.ORCHESTRATE,
        Capability.MEMORY_WRITE,
    },
    Role.STRATEGIST: {Capability.STRATEGY_WRITE, Capability.MEMORY_WRITE},
    Role.COPYWRITER: {Capability.CONTENT_WRITE, Capability.MEMORY_WRITE},
    Role.BRAND_REVIEWER: {Capability.REVIEW_BRAND, Capability.MEMORY_WRITE},
    Role.LEGAL_REVIEWER: {Capability.REVIEW_LEGAL, Capability.MEMORY_WRITE},
    Role.CLAIMS_REVIEWER: {Capability.REVIEW_CLAIMS, Capability.MEMORY_WRITE},
    Role.PUBLISHER: {Capability.CHANNEL_ADAPT, Capability.PUBLISH, Capability.MEMORY_WRITE},
}


class PermissionDenied(Exception):
    def __init__(self, actor: str, capability: Capability) -> None:
        self.actor = actor
        self.capability = capability
        super().__init__(f"{actor} lacks capability {capability.value!r}")


@dataclass(frozen=True)
class Principal:
    """An authenticated actor.

    Two distinct notions, mirroring band.ai's token propagation:

    * ``authority`` -- the carried security token: the set of scopes this actor
      is permitted to exercise *or pass downstream*. It only ever narrows as it
      hops through the mesh (human -> orchestrator -> reviewer).
    * effective ``capabilities`` -- what this actor may itself execute, namely
      its role's capabilities intersected with its carried authority.
    """

    id: str
    role: Role
    authority: frozenset[Capability]
    delegated_by: str | None = None

    @property
    def capabilities(self) -> frozenset[Capability]:
        return frozenset(ROLE_CAPABILITIES[self.role]) & self.authority

    @classmethod
    def root_human(cls, actor_id: str) -> "Principal":
        """The human principal: root authority (can do/delegate anything)."""
        return cls(id=actor_id, role=Role.HUMAN_PRINCIPAL,
                   authority=frozenset(Capability))

    @classmethod
    def for_role(cls, actor_id: str, role: Role) -> "Principal":
        """A standalone principal carrying full authority for its role."""
        return cls(id=actor_id, role=role, authority=frozenset(Capability))

    def can(self, capability: Capability) -> bool:
        return capability in self.capabilities

    def delegate(self, to_id: str, to_role: Role,
                 restrict: set[Capability] | frozenset[Capability] | None = None
                 ) -> "Principal":
        """Delegate downstream. The child carries this principal's authority
        (optionally further restricted); its *effective* capabilities are then
        bounded by its own role. Authority never widens."""
        new_authority = self.authority
        if restrict is not None:
            new_authority = frozenset(restrict) & self.authority
        return Principal(id=to_id, role=to_role, authority=new_authority,
                         delegated_by=self.id)


@dataclass
class AuditEntry:
    actor: str
    action: str
    capability: str | None
    allowed: bool
    detail: str = ""
    delegated_by: str | None = None
    created_at: datetime = field(default_factory=_now)

    def to_dict(self) -> dict:
        return {
            "actor": self.actor,
            "action": self.action,
            "capability": self.capability,
            "allowed": self.allowed,
            "detail": self.detail,
            "delegated_by": self.delegated_by,
            "created_at": self.created_at.isoformat(),
        }


class AuditTrail:
    """An append-only, queryable record of everything that happened."""

    def __init__(self) -> None:
        self._entries: list[AuditEntry] = []

    def record(self, entry: AuditEntry) -> AuditEntry:
        self._entries.append(entry)
        return entry

    @property
    def entries(self) -> list[AuditEntry]:
        return list(self._entries)

    def to_list(self) -> list[dict]:
        return [e.to_dict() for e in self._entries]


class PolicyEngine:
    """Enforces capabilities and writes to the audit trail."""

    def __init__(self, audit: AuditTrail | None = None) -> None:
        self.audit = audit or AuditTrail()

    def enforce(self, principal: Principal, capability: Capability, action: str,
                detail: str = "") -> None:
        allowed = principal.can(capability)
        self.audit.record(
            AuditEntry(
                actor=principal.id,
                action=action,
                capability=capability.value,
                allowed=allowed,
                detail=detail,
                delegated_by=principal.delegated_by,
            )
        )
        if not allowed:
            raise PermissionDenied(principal.id, capability)

    def note(self, actor: str, action: str, detail: str = "") -> None:
        """Record a non-capability event (e.g., stage transition)."""
        self.audit.record(
            AuditEntry(actor=actor, action=action, capability=None, allowed=True,
                       detail=detail)
        )
