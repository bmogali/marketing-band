"""Channel agent: adapts approved content per channel and publishes it."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..band.governance import Role
from ..band.runtime import RequestContext
from ..channels import CHANNEL_SPECS, assemble
from ..models import Channel, ContentDraft, Deliverable
from .base import ExpertAgent, as_list_str, as_str


class ChannelAgent(ExpertAgent):
    handle = "channel_publisher"
    display_name = "Channel Publisher"
    role = Role.PUBLISHER
    framework = "crewai"
    description = "Adapts approved content to each channel and publishes."
    system_prompt = (
        "You are a channel specialist. Adapt the approved master copy to the "
        "specified channel, honouring its norms and length. Keep all mandatory "
        "disclosures. Return JSON: headline, body, call_to_action, hashtags "
        "(list)."
    )

    async def act(self, ctx: RequestContext) -> tuple[str, dict[str, Any]]:
        draft = ContentDraft.model_validate(ctx.payload["draft"])
        channels = [Channel(c) for c in ctx.payload.get("channels", ["email"])]
        disclosures: list[str] = ctx.payload.get("disclosures", [])
        subject = ctx.payload.get("subject", "the product")
        publish = ctx.intent == "publish"

        outputs = []
        for channel in channels:
            spec = CHANNEL_SPECS[channel]
            body = (
                f"Master headline: {draft.headline}\n"
                f"Master body: {draft.body}\n"
                f"CTA: {draft.call_to_action}\n"
                f"Channel limit: {spec.max_chars} chars. "
                f"Hashtags allowed: {spec.supports_hashtags}."
            )
            data = await self._json(
                user=self._prompt("adapt_channels", draft.revision, subject, body,
                                  channel=channel.value)
            )
            content = assemble(
                channel=channel,
                headline=as_str(data.get("headline"), draft.headline),
                body=as_str(data.get("body"), draft.body),
                call_to_action=as_str(data.get("call_to_action"),
                                      draft.call_to_action),
                hashtags=as_list_str(data.get("hashtags")),
                disclosures=disclosures,
            )
            outputs.append(content)

        deliverable = Deliverable(
            campaign_id=ctx.campaign_id,
            channels=outputs,
            published_at=datetime.now(timezone.utc) if publish else None,
        )
        ctx.remember(
            ctx.memory.campaign(ctx.campaign_id),
            "deliverable" if publish else "channel_draft",
            f"{len(outputs)} channel asset(s): "
            + ", ".join(c.channel.value for c in outputs),
        )
        verb = "Published" if publish else "Adapted"
        warn = [c.channel.value for c in outputs if not c.within_limit]
        summary = f"{verb} {len(outputs)} channel asset(s)."
        if warn:
            summary += f" Over-limit (needs trim): {', '.join(warn)}."
        return summary, {"deliverable": deliverable.model_dump(mode="json")}
