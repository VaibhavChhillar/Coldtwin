"""FastAPI REST + WebSocket backend for Below Eight (ColdTwin)."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from coldtwin.agent import explain_and_draft
from coldtwin.config import PROJECT_ROOT
from coldtwin.models import Scenario, ScenarioType
from coldtwin.runtime import TwinRuntime
from coldtwin.snapshot import ActionSpec

app = FastAPI(
    title="Below Eight (ColdTwin) API",
    version="0.1.0",
    description="Last-mile vaccine cold-chain digital twin prototype (simulated sensor data).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

runtime = TwinRuntime()
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


@app.middleware("http")
async def strip_api_prefix(request: Request, call_next: Any) -> Any:
    """Allow single-origin frontend builds to call /api/* directly on FastAPI."""
    if request.url.path.startswith("/api/"):
        request.scope["path"] = request.url.path[4:]
    return await call_next(request)


if (FRONTEND_DIST / "assets").exists():
    app.mount(
        "/assets",
        StaticFiles(directory=str(FRONTEND_DIST / "assets")),
        name="frontend-assets",
    )


@app.get("/")
def serve_frontend() -> Any:
    """Serve built React SPA when frontend/dist is present."""
    index_file = FRONTEND_DIST / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"status": "ok", "message": "Below Eight (ColdTwin) API running."}


class ScenarioRequest(BaseModel):
    type: ScenarioType
    target: str
    severity: float = Field(0.85, gt=0.0, le=1.0)
    duration: float = Field(180.0, gt=0.0)


class WhatIfRequest(BaseModel):
    scenario: ScenarioRequest | None = None
    actions: list[ActionSpec] = Field(default_factory=list)


class ControlRequest(BaseModel):
    running: bool | None = None
    speed_multiplier: float | None = Field(None, ge=0.5, le=20.0)


class AgentExplainRequest(BaseModel):
    consignment_id: str | None = None


class RegionRequest(BaseModel):
    region_id: str


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "is_simulated": True}


@app.get("/network")
def get_network() -> dict[str, Any]:
    return runtime.get_network_state()


@app.get("/predictions")
def get_predictions() -> dict[str, Any]:
    return runtime.get_predictions()


@app.get("/regions")
def get_regions() -> dict[str, Any]:
    return {"active_region_id": runtime.region_id, "regions": runtime.list_regions()}


@app.post("/region")
def post_region(req: RegionRequest) -> dict[str, Any]:
    return runtime.set_region(req.region_id)


@app.post("/scenario")
def post_scenario(req: ScenarioRequest) -> dict[str, Any]:
    return runtime.inject_scenario(
        scen_type=req.type,
        target=req.target,
        severity=req.severity,
        duration=req.duration,
    )


@app.post("/whatif")
def post_whatif(req: WhatIfRequest) -> dict[str, Any]:
    scen: Scenario | None = None
    if req.scenario is not None:
        scen = Scenario(
            id="WHATIF_SCEN",
            type=req.scenario.type,
            start_time=float(runtime.sim.env.now),
            duration=req.scenario.duration,
            severity=req.scenario.severity,
            target=req.scenario.target,
        )
    return runtime.run_whatif(scenario=scen, actions=req.actions)


@app.get("/recommendations")
def get_recommendations() -> dict[str, Any]:
    return runtime.get_recommendations()


@app.post("/approve")
def post_approve(action: ActionSpec) -> dict[str, Any]:
    return runtime.approve_action(action)


@app.post("/sim/control")
def post_sim_control(req: ControlRequest) -> dict[str, Any]:
    return runtime.set_control(
        running=req.running, speed_multiplier=req.speed_multiplier
    )


@app.post("/sim/step")
def post_sim_step(minutes: float = 5.0) -> dict[str, Any]:
    return runtime.tick(delta_min=minutes)


@app.post("/demo/start")
def post_demo_start() -> dict[str, Any]:
    return runtime.start_demo()


@app.post("/demo/disrupt")
def post_demo_disrupt() -> dict[str, Any]:
    return runtime.trigger_demo_disruption()


@app.post("/demo/reset")
def post_demo_reset() -> dict[str, Any]:
    return runtime.reset(seed=42, demo_mode=False)


@app.post("/agent/explain")
async def post_agent_explain(req: AgentExplainRequest | None = None) -> dict[str, Any]:
    """Return plain-language twin explanation and field message (non-blocking)."""
    state = runtime.get_network_state(include_full_history=False)
    recs = runtime.get_recommendations(include_trajectories=False)
    cons_id = req.consignment_id if req is not None else None
    return await run_in_threadpool(explain_and_draft, state, recs, cons_id)


@app.websocket("/ws")
async def websocket_stream(ws: WebSocket) -> None:
    """Stream live digital-twin state and compact history deltas at 1 update/sec."""
    await ws.accept()
    try:
        while True:
            payload = runtime.pop_ws_payload()
            await ws.send_json(payload)
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        return
