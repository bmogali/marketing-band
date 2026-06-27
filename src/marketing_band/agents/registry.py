"""Registry of expert agents that make up the marketing mesh."""

from __future__ import annotations

from ..config import Settings
from ..llm.base import LLMClient
from .base import ExpertAgent
from .channel import ChannelAgent
from .copywriter import CopywriterAgent
from .reviewers import BrandAgent, ClaimsAgent, LegalAgent
from .strategy import StrategyAgent

# Order matters only for display; orchestration order is in the workflow.
AGENT_CLASSES: list[type[ExpertAgent]] = [
    StrategyAgent,
    CopywriterAgent,
    BrandAgent,
    LegalAgent,
    ClaimsAgent,
    ChannelAgent,
]

# Lightweight spec for docs / cloud registration scripts.
AGENT_SPECS = [
    {
        "key": cls.handle,
        "display_name": cls.display_name,
        "role": cls.role.value,
        "framework": cls.framework,
        "description": cls.description,
    }
    for cls in AGENT_CLASSES
]


def build_agents(llm: LLMClient, settings: Settings) -> dict[str, ExpertAgent]:
    """Instantiate every expert agent, keyed by its @mention handle."""
    return {cls.handle: cls(llm=llm, settings=settings) for cls in AGENT_CLASSES}
