"""Per-channel formatting rules and assembly of final channel content."""

from __future__ import annotations

from dataclasses import dataclass

from .models import Channel, ChannelContent


@dataclass(frozen=True)
class ChannelSpec:
    channel: Channel
    max_chars: int                 # max length of the assembled body
    supports_headline: bool
    supports_hashtags: bool
    disclosure_inline: bool        # inline (True) vs. footer/link (False)


CHANNEL_SPECS: dict[Channel, ChannelSpec] = {
    Channel.EMAIL: ChannelSpec(Channel.EMAIL, 5000, True, False, False),
    Channel.BLOG: ChannelSpec(Channel.BLOG, 20000, True, False, False),
    Channel.LINKEDIN: ChannelSpec(Channel.LINKEDIN, 3000, False, True, True),
    Channel.INSTAGRAM: ChannelSpec(Channel.INSTAGRAM, 2200, False, True, True),
    Channel.TWITTER: ChannelSpec(Channel.TWITTER, 280, False, True, True),
    Channel.PUSH: ChannelSpec(Channel.PUSH, 140, True, False, False),
}


def assemble(
    *,
    channel: Channel,
    headline: str | None,
    body: str,
    call_to_action: str | None,
    hashtags: list[str],
    disclosures: list[str],
) -> ChannelContent:
    spec = CHANNEL_SPECS[channel]
    hashtags = hashtags if spec.supports_hashtags else []
    headline = headline if spec.supports_headline else None

    parts: list[str] = []
    if headline:
        parts.append(headline)
    parts.append(body)
    if call_to_action:
        parts.append(call_to_action if channel != Channel.EMAIL else f"→ {call_to_action}")
    if hashtags:
        parts.append(" ".join(hashtags))
    if disclosures and spec.disclosure_inline:
        parts.append(" ".join(f"({d})" for d in disclosures))

    assembled = "\n".join(parts)
    if disclosures and not spec.disclosure_inline:
        # footer placement
        assembled += "\n\n—\n" + "\n".join(disclosures)

    count = len(assembled)
    within = count <= spec.max_chars
    notes = "" if within else (
        f"Exceeds {channel.value} limit by {count - spec.max_chars} chars; "
        "trim before publishing."
    )

    return ChannelContent(
        channel=channel,
        headline=headline,
        body=body,
        call_to_action=call_to_action,
        hashtags=hashtags,
        disclosures=disclosures,
        character_count=count,
        within_limit=within,
        notes=notes,
    )
