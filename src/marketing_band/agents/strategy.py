"""Strategy agent: turns a raw idea/intent/brief into a creative strategy."""

from __future__ import annotations

from typing import Any

from ..band.governance import Role
from ..band.memory import SCOPE_BRAND
from ..band.runtime import RequestContext
from ..models import Brief, Channel, StrategyBrief
from .base import ExpertAgent, as_list_str, as_str


class StrategyAgent(ExpertAgent):
    handle = "strategist"
    display_name = "Strategy Lead"
    role = Role.STRATEGIST
    framework = "anthropic"
    description = "Turns briefs into audience, positioning, messaging and metrics."
    system_prompt = (
        "You are a senior marketing strategist. Given a brief and the brand "
        "guidelines, produce a tight creative strategy. Be specific and avoid "
        "hype. Return JSON with keys: audience, positioning, key_messages (list), "
        "tone, value_props (list), success_metrics (list), mandatory_inclusions "
        "(list), risks (list)."
    )

    async def act(self, ctx: RequestContext) -> tuple[str, dict[str, Any]]:
        brief = Brief.model_validate(ctx.payload["brief"])
        brand = ctx.memory.render(SCOPE_BRAND)

        body = (
            f"Brief intent: {brief.intent}\n"
            f"Product: {brief.product or 'n/a'}\n"
            f"Audience hint: {brief.audience or 'infer'}\n"
            f"Goals: {', '.join(brief.goals) or 'infer'}\n"
            f"Channels: {', '.join(c.value for c in brief.channels)}\n"
            f"Industry: {brief.industry}\n"
            f"Constraints: {', '.join(brief.constraints) or 'none'}\n\n"
            f"BRAND GUIDELINES:\n{brand}"
        )
        subject = brief.product or brief.intent
        data = await self._json(user=self._prompt("strategy", 0, subject, body))

        strategy = StrategyBrief(
            audience=as_str(data.get("audience"), brief.audience or "target audience"),
            positioning=as_str(data.get("positioning")),
            key_messages=as_list_str(data.get("key_messages")) or ["(none)"],
            tone=as_str(data.get("tone"), "clear and confident"),
            value_props=as_list_str(data.get("value_props")),
            success_metrics=as_list_str(data.get("success_metrics")),
            mandatory_inclusions=as_list_str(data.get("mandatory_inclusions")),
            risks=as_list_str(data.get("risks")),
            channels=brief.channels or [Channel.EMAIL],
        )

        ctx.remember(
            ctx.memory.campaign(ctx.campaign_id), "strategy",
            f"Positioning: {strategy.positioning}\nTone: {strategy.tone}\n"
            f"Key messages: {strategy.key_messages}",
        )
        summary = (
            f"Strategy ready. Audience: {strategy.audience}. Tone: {strategy.tone}. "
            f"{len(strategy.key_messages)} key messages."
        )
        return summary, {"strategy": strategy.model_dump(mode="json")}
