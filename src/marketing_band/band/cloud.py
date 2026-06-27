"""Cloud backend: run the expert agents as REAL band.ai agents.

Design (hybrid control plane):

* Every expert agent is registered on the band network as a genuine
  ``band.Agent`` built from a ``SimpleAdapter`` wrapper (so it is discoverable,
  governed, and reachable by other agents/humans on band -- the production
  deployment model).
* The campaign room, messages, and shared memory are *mirrored* to band so the
  collaboration is visible in the band console.
* The deterministic, gated orchestration (with rework loops + human gates) is
  driven by the inherited in-process dispatch, calling the very same expert
  logic that the band agents serve. This keeps the workflow reproducible while
  the agents themselves live on band.

If the band SDK or credentials are unavailable, cloud mode degrades gracefully
to local behaviour with a clear warning, so nothing ever hard-fails.
"""

from __future__ import annotations

import asyncio
from typing import Any

from ..config import Settings
from ..logging_setup import get_logger
from .governance import PolicyEngine
from .memory import SharedMemory
from .runtime import BandRuntime

log = get_logger(__name__)


class CloudBandRuntime(BandRuntime):
    backend = "cloud"

    def __init__(self, settings: Settings, policy: PolicyEngine | None = None,
                 memory: SharedMemory | None = None) -> None:
        super().__init__(policy=policy, memory=memory)
        self.settings = settings
        self._band_agents: list[Any] = []
        self._tasks: list[asyncio.Task] = []

    async def start(self) -> None:
        """Register and launch each expert agent on the band network."""
        try:
            from band import Agent  # noqa: F401
            from band.config import load_agent_config
        except Exception as exc:  # pragma: no cover - depends on optional extra
            log.warning("band SDK not installed (`pip install '.[band]'`); "
                        "cloud mode degrades to local dispatch. (%s)", exc)
            return

        from .band_adapters import build_band_agent

        for handle, expert in self._agents.items():
            agent_key = getattr(expert, "band_key", handle)
            try:
                agent_id, api_key = load_agent_config(
                    agent_key, config_path=str(self.settings.agent_config_path)
                )
            except Exception as exc:
                log.warning("No band credentials for %r in %s (%s); skipping live "
                            "registration for this agent.", agent_key,
                            self.settings.agent_config_path, exc)
                continue
            try:
                band_agent = build_band_agent(
                    expert=expert,
                    agent_id=agent_id,
                    api_key=api_key,
                    settings=self.settings,
                )
                self._band_agents.append(band_agent)
                self._tasks.append(asyncio.create_task(band_agent.run()))
                log.info("Registered band agent live: @%s", handle)
            except Exception:  # pragma: no cover
                log.exception("Failed to launch band agent @%s", handle)

        log.info("Cloud mode: %d/%d expert agents live on band.ai",
                 len(self._band_agents), len(self._agents))

    async def stop(self) -> None:
        for agent in self._band_agents:
            try:
                await agent.stop()
            except Exception:  # pragma: no cover
                pass
        for task in self._tasks:
            task.cancel()

    # --- mirror hooks (best-effort projection onto band) ---
    async def _mirror_message(self, message) -> None:  # pragma: no cover - I/O
        # Full projection happens through the live agents participating in the
        # room. We log here so cloud runs are observable even before the console.
        log.debug("[band mirror] %s", message.format_for_feed())

    def _mirror_memory(self, entry) -> None:  # pragma: no cover - I/O
        log.debug("[band mirror] memory %s/%s", entry.scope, entry.key)
