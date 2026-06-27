"""Review-gate agents: brand, legal/compliance, and claims/disclosure.

Each returns a structured ``ReviewVerdict``. Blocking issues (HIGH/CRITICAL)
drive the orchestrator's rework loop; ``required_disclosure`` values flow to the
channel agent so disclaimers are attached to every published asset.
"""

from __future__ import annotations

from typing import Any

from ..band.governance import Role
from ..band.memory import SCOPE_BRAND, SCOPE_CLAIMS, SCOPE_COMPLIANCE
from ..band.runtime import RequestContext
from ..models import (
    ContentDraft,
    Issue,
    ReviewStatus,
    ReviewType,
    ReviewVerdict,
    Severity,
)
from .base import ExpertAgent, as_float, as_opt_str, as_str


def _coerce_severity(value: Any) -> Severity:
    try:
        return Severity(str(value).lower())
    except ValueError:
        return Severity.MEDIUM


def _coerce_status(value: Any, issues: list[Issue]) -> ReviewStatus:
    try:
        return ReviewStatus(str(value).lower())
    except ValueError:
        return (
            ReviewStatus.CHANGES_REQUESTED
            if any(i.blocking for i in issues)
            else ReviewStatus.APPROVED
        )


def _parse_issues(raw: Any) -> list[Issue]:
    if isinstance(raw, dict):  # some models wrap a single issue in an object
        raw = [raw]
    issues: list[Issue] = []
    for item in raw or []:
        if isinstance(item, str):
            item = {"description": item}
        if not isinstance(item, dict):
            continue
        issues.append(
            Issue(
                severity=_coerce_severity(item.get("severity", "medium")),
                category=as_str(item.get("category"), "general"),
                description=as_str(item.get("description")),
                location=as_opt_str(item.get("location")),
                recommendation=as_str(item.get("recommendation")),
                required_disclosure=as_opt_str(item.get("required_disclosure")),
            )
        )
    return issues


class ReviewerAgent(ExpertAgent):
    uses_review_model = True
    review_type: ReviewType = ReviewType.BRAND
    intent: str = "review_brand"
    memory_scope: str = SCOPE_BRAND

    async def act(self, ctx: RequestContext) -> tuple[str, dict[str, Any]]:
        draft = ContentDraft.model_validate(ctx.payload["draft"])
        revision = draft.revision
        subject = ctx.payload.get("subject", "the product")
        rules = ctx.memory.render(self.memory_scope)

        body = (
            f"CONTENT UNDER REVIEW (revision {revision}):\n"
            f"Headline: {draft.headline}\n"
            f"Body: {draft.body}\n"
            f"CTA: {draft.call_to_action}\n"
            f"Claims: {draft.claims}\n\n"
            f"APPLICABLE RULES:\n{rules}"
        )
        data = await self._json(
            user=self._prompt(self.intent, revision, subject, body)
        )

        issues = _parse_issues(data.get("issues"))
        status = _coerce_status(data.get("status"), issues)
        verdict = ReviewVerdict(
            reviewer=self.handle,
            review_type=self.review_type,
            status=status,
            score=min(max(as_float(data.get("score"), 1.0), 0.0), 1.0),
            summary=as_str(data.get("summary")),
            issues=issues,
            reviewed_revision=revision,
        )

        ctx.remember(
            ctx.memory.campaign(ctx.campaign_id),
            f"review_{self.review_type.value}_v{revision}",
            f"{status.value}: {verdict.summary} "
            f"({len(verdict.blocking_issues)} blocking)",
        )
        n_block = len(verdict.blocking_issues)
        summary = (
            f"{self.review_type.value.title()} review v{revision}: "
            f"{status.value} ({n_block} blocking issue(s))."
        )
        return summary, {"verdict": verdict.model_dump(mode="json")}


class BrandAgent(ReviewerAgent):
    handle = "brand_guardian"
    display_name = "Brand Guardian"
    role = Role.BRAND_REVIEWER
    framework = "custom"
    description = "Checks voice, tone, vocabulary and brand rule compliance."
    review_type = ReviewType.BRAND
    intent = "review_brand"
    memory_scope = SCOPE_BRAND
    system_prompt = (
        "You are a brand guardian. Check the content against the brand "
        "guidelines for voice, tone, vocabulary, and formatting. Flag hype "
        "words and off-brand phrasing. Return JSON: status (approved | "
        "changes_requested | rejected), score (0-1), summary, issues (list of "
        "{severity, category, description, location, recommendation}). Use "
        "severity high/critical only for genuinely blocking problems."
    )


class LegalAgent(ReviewerAgent):
    handle = "legal_counsel"
    display_name = "Legal & Compliance Counsel"
    role = Role.LEGAL_REVIEWER
    framework = "anthropic"
    description = "Reviews for advertising law, IP, privacy and regulatory risk."
    review_type = ReviewType.LEGAL
    intent = "review_legal"
    memory_scope = SCOPE_COMPLIANCE
    system_prompt = (
        "You are marketing legal counsel. Review the content against the "
        "compliance rules for misleading claims, unqualified guarantees, "
        "comparative claims without support, IP issues, privacy, and regulated "
        "domains. Return JSON: status (approved | changes_requested | rejected), "
        "score (0-1), summary, issues (list of {severity, category, description, "
        "location, recommendation}). Unqualified absolute guarantees are high "
        "severity (blocking)."
    )


class ClaimsAgent(ReviewerAgent):
    handle = "claims_auditor"
    display_name = "Claims & Disclosure Auditor"
    role = Role.CLAIMS_REVIEWER
    framework = "pydantic-ai"
    description = "Validates claim substantiation and required disclosures."
    review_type = ReviewType.CLAIMS
    intent = "review_claims"
    memory_scope = SCOPE_CLAIMS
    system_prompt = (
        "You are a claims and disclosure auditor. Using the claims library, "
        "classify each claim's substantiation tier and determine required "
        "disclosures. Unsubstantiated quantitative or absolute claims are high "
        "severity (blocking). For every triggered disclosure, set "
        "required_disclosure on the issue. Return JSON: status (approved | "
        "changes_requested | rejected), score (0-1), summary, issues (list of "
        "{severity, category, description, location, recommendation, "
        "required_disclosure})."
    )
