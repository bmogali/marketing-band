"""Bridge expert agents to the real band.ai SDK.

Each expert agent is wrapped in a ``SimpleAdapter`` so it can run as a genuine
``band.Agent`` on the band network. When another participant @mentions the agent
in a band room, ``on_message`` runs the expert's logic and posts the reply via
the platform-provided ``band_send_message`` tool.

This module is only imported in cloud mode (it requires the ``band`` extra).
"""

from __future__ import annotations

import json
from typing import Any

from ..config import Settings
from ..logging_setup import get_logger

log = get_logger(__name__)


def build_band_agent(*, expert: Any, agent_id: str, api_key: str,
                     settings: Settings) -> Any:
    """Construct a live ``band.Agent`` that serves an expert agent's logic."""

    from band import Agent
    from band.core import AgentToolsProtocol, PlatformMessage, SimpleAdapter

    class ExpertBandAdapter(SimpleAdapter):  # type: ignore[misc]
        """Serves one expert agent over band's message routing."""

        async def on_started(self, agent_name: str, agent_description: str) -> None:
            log.info("band agent online: %s", agent_name)

        async def on_message(
            self,
            msg: "PlatformMessage",
            tools: "AgentToolsProtocol",
            history: Any,
            participants_msg: str | None,
            contacts_msg: str | None,
            *,
            is_session_bootstrap: bool,
            room_id: str,
        ) -> None:
            # The request payload is carried as JSON in the message metadata, with
            # a plain-text fallback for human-authored asks.
            payload: dict[str, Any] = {}
            meta = getattr(msg, "metadata", None)
            if isinstance(meta, dict):
                payload = meta.get("payload", {}) or {}
            intent = (meta or {}).get("intent") if isinstance(meta, dict) else None
            content, reply_payload = await expert.run_on_band(
                intent=intent, payload=payload, text=msg.content
            )
            # Reply into the room, @mentioning the original sender.
            mention = getattr(msg, "sender_name", None)
            await tools.band_send_message(
                content=content + "\n\n```json\n"
                + json.dumps(reply_payload, default=str) + "\n```",
                mentions=[mention] if mention else None,
            )

    adapter = ExpertBandAdapter()
    return Agent.create(
        adapter=adapter,
        agent_id=agent_id,
        api_key=api_key,
        ws_url=settings.band_ws_url,
        rest_url=settings.band_rest_url,
    )
