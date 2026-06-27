"""Typed domain models for the marketing content pipeline.

These flow between agents as message payloads and are persisted to the
campaign's audit trail and shared memory.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field


def _uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- #
# Enumerations
# --------------------------------------------------------------------------- #
class Channel(str, Enum):
    EMAIL = "email"
    TWITTER = "twitter"
    LINKEDIN = "linkedin"
    INSTAGRAM = "instagram"
    BLOG = "blog"
    PUSH = "push"


class Stage(str, Enum):
    INTAKE = "intake"
    STRATEGY = "strategy"
    GENERATION = "generation"
    BRAND_REVIEW = "brand_review"
    LEGAL_REVIEW = "legal_review"
    CLAIMS_REVIEW = "claims_review"
    CHANNEL_ADAPTATION = "channel_adaptation"
    HUMAN_APPROVAL = "human_approval"
    PUBLISHED = "published"
    REJECTED = "rejected"


class ReviewType(str, Enum):
    BRAND = "brand"
    LEGAL = "legal"
    CLAIMS = "claims"


class ReviewStatus(str, Enum):
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"
    REJECTED = "rejected"


class Severity(str, Enum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @property
    def is_blocking(self) -> bool:
        return self in (Severity.HIGH, Severity.CRITICAL)


# --------------------------------------------------------------------------- #
# Inputs
# --------------------------------------------------------------------------- #
class Brief(BaseModel):
    """The idea / intent / brief that kicks off a campaign."""

    id: str = Field(default_factory=lambda: _uid("brief"))
    intent: str
    product: str | None = None
    audience: str | None = None
    goals: list[str] = Field(default_factory=list)
    channels: list[Channel] = Field(default_factory=lambda: [Channel.EMAIL])
    constraints: list[str] = Field(default_factory=list)
    brand_id: str = "default"
    industry: str = "general"
    submitted_by: str = "human:marketer"
    created_at: datetime = Field(default_factory=_now)


# --------------------------------------------------------------------------- #
# Strategy
# --------------------------------------------------------------------------- #
class StrategyBrief(BaseModel):
    audience: str
    positioning: str
    key_messages: list[str]
    tone: str
    value_props: list[str] = Field(default_factory=list)
    success_metrics: list[str] = Field(default_factory=list)
    mandatory_inclusions: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    channels: list[Channel] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Content
# --------------------------------------------------------------------------- #
class ContentDraft(BaseModel):
    """Channel-neutral master content. The channel agent adapts this per surface."""

    id: str = Field(default_factory=lambda: _uid("draft"))
    revision: int = 0
    headline: str
    body: str
    call_to_action: str
    claims: list[str] = Field(
        default_factory=list, description="Factual/marketing claims made by the copy."
    )
    rationale: str = ""
    created_at: datetime = Field(default_factory=_now)


# --------------------------------------------------------------------------- #
# Reviews & rework
# --------------------------------------------------------------------------- #
class Issue(BaseModel):
    id: str = Field(default_factory=lambda: _uid("issue"))
    severity: Severity
    category: str
    description: str
    location: str | None = None
    recommendation: str = ""
    required_disclosure: str | None = None

    @property
    def blocking(self) -> bool:
        return self.severity.is_blocking


class ReviewVerdict(BaseModel):
    id: str = Field(default_factory=lambda: _uid("review"))
    reviewer: str
    review_type: ReviewType
    status: ReviewStatus
    score: float = Field(default=1.0, ge=0.0, le=1.0)
    summary: str = ""
    issues: list[Issue] = Field(default_factory=list)
    reviewed_revision: int = 0
    created_at: datetime = Field(default_factory=_now)

    @property
    def blocking_issues(self) -> list[Issue]:
        return [i for i in self.issues if i.blocking]

    @property
    def required_disclosures(self) -> list[str]:
        return [i.required_disclosure for i in self.issues if i.required_disclosure]


class RevisionRecord(BaseModel):
    revision: int
    triggered_by: list[ReviewType]
    feedback: list[Issue]
    created_at: datetime = Field(default_factory=_now)


# --------------------------------------------------------------------------- #
# Channel deliverables
# --------------------------------------------------------------------------- #
class ChannelContent(BaseModel):
    channel: Channel
    headline: str | None = None
    body: str
    call_to_action: str | None = None
    hashtags: list[str] = Field(default_factory=list)
    disclosures: list[str] = Field(default_factory=list)
    character_count: int = 0
    within_limit: bool = True
    notes: str = ""


class Deliverable(BaseModel):
    campaign_id: str
    channels: list[ChannelContent] = Field(default_factory=list)
    approved_by: str | None = None
    published_at: datetime | None = None


# --------------------------------------------------------------------------- #
# Human decisions
# --------------------------------------------------------------------------- #
class HumanDecision(BaseModel):
    gate: str
    decision: str  # approve | reject | revise
    actor: str
    note: str = ""
    created_at: datetime = Field(default_factory=_now)


# --------------------------------------------------------------------------- #
# Campaign state (the single source of truth for a run)
# --------------------------------------------------------------------------- #
class CampaignState(BaseModel):
    id: str = Field(default_factory=lambda: _uid("camp"))
    room_id: str | None = None
    brief: Brief
    stage: Stage = Stage.INTAKE
    status: str = "running"  # running | published | rejected | failed

    strategy: StrategyBrief | None = None
    draft: ContentDraft | None = None
    reviews: list[ReviewVerdict] = Field(default_factory=list)
    revisions: list[RevisionRecord] = Field(default_factory=list)
    deliverable: Deliverable | None = None
    human_decisions: list[HumanDecision] = Field(default_factory=list)

    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)

    @property
    def revision_count(self) -> int:
        return self.draft.revision if self.draft else 0

    def reviews_for_revision(self, revision: int) -> list[ReviewVerdict]:
        return [r for r in self.reviews if r.reviewed_revision == revision]

    def touch(self) -> None:
        self.updated_at = _now()
