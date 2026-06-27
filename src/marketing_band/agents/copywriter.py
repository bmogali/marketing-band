"""Copywriter agent: generates and (on rework) revises channel-neutral content."""

from __future__ import annotations

from typing import Any

from ..band.governance import Role
from ..band.memory import SCOPE_BRAND
from ..band.runtime import RequestContext
from ..models import ContentDraft, Issue, StrategyBrief
from .base import ExpertAgent, as_list_str, as_str


class CopywriterAgent(ExpertAgent):
    handle = "copywriter"
    display_name = "Copywriter"
    role = Role.COPYWRITER
    framework = "langgraph"
    description = "Writes master marketing copy and revises it against feedback."
    system_prompt = (
        "You are an expert marketing copywriter. Using the strategy and brand "
        "guidelines, write compelling, on-brand master copy. If reviewer "
        "feedback is provided, revise to resolve every blocking issue while "
        "keeping the message strong. Avoid absolute guarantees and unsupported "
        "numbers. Return JSON with keys: headline, body, call_to_action, "
        "claims (list of factual/marketing claims you make), rationale."
    )

    async def act(self, ctx: RequestContext) -> tuple[str, dict[str, Any]]:
        strategy = StrategyBrief.model_validate(ctx.payload["strategy"])
        revision = int(ctx.payload.get("revision", 0))
        subject = ctx.payload.get("subject", "the product")
        feedback = [Issue.model_validate(i) for i in ctx.payload.get("feedback", [])]
        brand = ctx.memory.render(SCOPE_BRAND)

        fb_text = "none"
        if feedback:
            fb_text = "\n".join(
                f"- [{i.severity.value}] ({i.category}) {i.description} "
                f"=> {i.recommendation}" for i in feedback
            )

        body = (
            f"Positioning: {strategy.positioning}\n"
            f"Tone: {strategy.tone}\n"
            f"Key messages: {strategy.key_messages}\n"
            f"Value props: {strategy.value_props}\n"
            f"Mandatory inclusions: {strategy.mandatory_inclusions}\n\n"
            f"REVIEWER FEEDBACK TO RESOLVE:\n{fb_text}\n\n"
            f"BRAND GUIDELINES:\n{brand}"
        )
        data = await self._json(
            user=self._prompt("generate_content", revision, subject, body)
        )

        draft = ContentDraft(
            revision=revision,
            headline=as_str(data.get("headline")),
            body=as_str(data.get("body")),
            call_to_action=as_str(data.get("call_to_action")),
            claims=as_list_str(data.get("claims")),
            rationale=as_str(data.get("rationale")),
        )
        action = "Revised" if revision > 0 else "Drafted"
        ctx.remember(
            ctx.memory.campaign(ctx.campaign_id), f"draft_v{revision}",
            f"{draft.headline}\n{draft.body}\nCTA: {draft.call_to_action}",
        )
        summary = f"{action} content v{revision}: \"{draft.headline}\""
        return summary, {"draft": draft.model_dump(mode="json")}
