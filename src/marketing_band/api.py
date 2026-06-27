"""FastAPI app: submit campaigns, watch the room live, resolve human gates.

Runs every campaign with ``human_mode=api`` so approval gates surface as
``decision_required`` events and are resolved through ``POST /decide`` (or the
dashboard buttons).
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from .agents.registry import AGENT_SPECS
from .band.types import Event
from .config import HumanMode, get_settings
from .human import HumanGateManager
from .logging_setup import get_logger, setup_logging
from .models import Brief, Channel, CampaignState
from .orchestrator import CampaignOrchestrator

log = get_logger(__name__)
setup_logging()

app = FastAPI(title="marketing-band", version="0.1.0")

WEB_DIR = Path(__file__).resolve().parent / "web"


class CampaignRun:
    """Holds the live state of one campaign run for the API."""

    def __init__(self, brief: Brief) -> None:
        settings = get_settings()
        settings.human_mode = HumanMode.API
        self.human = HumanGateManager(HumanMode.API)
        self.orch = CampaignOrchestrator(settings=settings, human=self.human)
        self.state = CampaignState(brief=brief)
        self.events: list[dict[str, Any]] = []
        self._subscribers: list[asyncio.Queue] = []
        self.orch.runtime.subscribe(self._collect)
        self.task: asyncio.Task | None = None

    def _collect(self, event: Event) -> None:
        payload = event.to_dict()
        self.events.append(payload)
        for q in list(self._subscribers):
            q.put_nowait(payload)

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._subscribers.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        if q in self._subscribers:
            self._subscribers.remove(q)

    async def run(self) -> None:
        try:
            await self.orch.run_campaign(self.state.brief, state=self.state)
        finally:
            await self.orch.close()


RUNS: dict[str, CampaignRun] = {}


class BriefRequest(BaseModel):
    intent: str
    product: str | None = None
    audience: str | None = None
    goals: list[str] = []
    channels: list[Channel] = [Channel.EMAIL, Channel.TWITTER, Channel.LINKEDIN]
    industry: str = "general"


class DecisionRequest(BaseModel):
    gate: str
    decision: str
    actor: str = "human:dashboard"
    note: str = ""


@app.get("/api/agents")
def list_agents() -> list[dict[str, Any]]:
    return AGENT_SPECS


@app.post("/api/campaigns")
async def create_campaign(req: BriefRequest) -> dict[str, Any]:
    brief = Brief(**req.model_dump())
    run = CampaignRun(brief)
    RUNS[run.state.id] = run
    run.task = asyncio.create_task(run.run())
    return {"campaign_id": run.state.id, "status": run.state.status}


@app.get("/api/campaigns")
def list_campaigns() -> list[dict[str, Any]]:
    return [
        {"campaign_id": cid, "status": r.state.status, "stage": r.state.stage.value,
         "subject": r.state.brief.product or r.state.brief.intent}
        for cid, r in RUNS.items()
    ]


@app.get("/api/campaigns/{campaign_id}")
def get_campaign(campaign_id: str) -> dict[str, Any]:
    run = _get(campaign_id)
    return {
        "campaign_id": campaign_id,
        "state": run.state.model_dump(mode="json"),
        "pending_gates": [
            {"gate": p.gate, "prompt": p.prompt, "options": p.options}
            for p in run.human.pending
        ],
        "audit": run.orch.runtime.policy.audit.to_list(),
        "interactions": run.orch.runtime.interactions,
    }


@app.get("/api/campaigns/{campaign_id}/interactions")
def get_interactions(campaign_id: str) -> dict[str, Any]:
    run = _get(campaign_id)
    return {"interactions": run.orch.runtime.interactions}


@app.get("/api/campaigns/{campaign_id}/events")
def get_events(campaign_id: str, since: int = 0) -> dict[str, Any]:
    run = _get(campaign_id)
    return {"events": run.events[since:], "total": len(run.events)}


@app.post("/api/campaigns/{campaign_id}/decide")
def decide(campaign_id: str, req: DecisionRequest) -> dict[str, Any]:
    run = _get(campaign_id)
    ok = run.human.resolve(campaign_id, req.gate, req.decision, req.actor, req.note)
    if not ok:
        raise HTTPException(404, f"No pending gate {req.gate!r} for this campaign")
    return {"resolved": True, "gate": req.gate, "decision": req.decision}


@app.websocket("/ws/{campaign_id}")
async def ws_events(websocket: WebSocket, campaign_id: str) -> None:
    await websocket.accept()
    run = RUNS.get(campaign_id)
    if run is None:
        await websocket.close(code=4004)
        return
    # Replay history, then stream live.
    for event in list(run.events):
        await websocket.send_json(event)
    q = run.subscribe()
    try:
        while True:
            event = await q.get()
            await websocket.send_json(event)
    except WebSocketDisconnect:
        pass
    finally:
        run.unsubscribe(q)


@app.get("/", response_class=HTMLResponse)
def dashboard() -> str:
    path = WEB_DIR / "dashboard.html"
    return path.read_text(encoding="utf-8")


def _get(campaign_id: str) -> CampaignRun:
    run = RUNS.get(campaign_id)
    if run is None:
        raise HTTPException(404, "Unknown campaign")
    return run
