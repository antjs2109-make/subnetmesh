"""FastAPI application: REST API + static web console for SubnetMesh."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from subnetmesh import __version__
from subnetmesh.catalog import APP_NAME, SAMPLE_TASKS, SCENARIOS, get_scenario, get_subnet_catalog
from subnetmesh.models import Capability, Policy, jsonable
from subnetmesh.orchestrator import Orchestrator

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class RunRequest(BaseModel):
    task: str = Field(min_length=3, max_length=800)
    scenario: str = Field(default="calm")
    seed: int = Field(default=7, ge=0, le=1_000_000)
    quality: float = Field(default=0.50, ge=0.0, le=1.0)
    latency: float = Field(default=0.25, ge=0.0, le=1.0)
    cost: float = Field(default=0.25, ge=0.0, le=1.0)
    reliability: float = Field(default=0.15, ge=0.0, le=1.0)
    verify: bool = True
    max_attempts: int = Field(default=3, ge=1, le=5)


def create_app(runtime: Orchestrator | None = None) -> FastAPI:
    rt = runtime or Orchestrator()
    app = FastAPI(title=APP_NAME, version=__version__, docs_url="/api/docs", openapi_url="/api/openapi.json")

    def _network_payload() -> dict[str, Any]:
        return {
            "mode": "simulator",
            "route_clock": rt.state.route_clock,
            "runs": rt.runs,
            "subnets": rt.state.snapshot(rt.catalog),
            "ledger": {
                "length": len(rt.ledger.records),
                "head_hash": rt.ledger.head_hash(),
                "valid": rt.ledger.verify().valid,
            },
        }

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "name": APP_NAME, "version": __version__, "mode": "simulator"}

    @app.get("/api/meta")
    def meta() -> dict[str, Any]:
        catalog = get_subnet_catalog()
        return {
            "name": APP_NAME,
            "version": __version__,
            "tagline": "Bittensor multi-subnet agent router & cross-verifier",
            "mode": "simulator",
            "subnets": [
                {
                    "netuid": s.netuid,
                    "name": s.name,
                    "role": s.role,
                    "source": s.source,
                    "capabilities": {c.value: s.capabilities[c] for c in Capability},
                    "base_latency_ms": s.base_latency_ms,
                    "cost_tao": s.cost_tao,
                    "endpoint_count": len(s.endpoints),
                }
                for s in catalog
            ],
            "scenarios": [
                {"name": sc.name.value, "label": sc.label, "description": sc.description}
                for sc in SCENARIOS.values()
            ],
            "sample_tasks": [dict(t) for t in SAMPLE_TASKS],
            "defaults": {
                "seed": 7,
                "scenario": "calm",
                "quality": 0.50,
                "latency": 0.25,
                "cost": 0.25,
                "reliability": 0.15,
                "verify": True,
            },
            "thresholds": {"agreement": 0.40, "success_f1": 0.75, "quarantine_trust": 0.25},
        }

    @app.get("/api/network")
    def network() -> dict[str, Any]:
        return _network_payload()

    @app.post("/api/run")
    def run(req: RunRequest) -> JSONResponse:
        task = req.task.strip()
        if len(task) < 3:
            raise HTTPException(status_code=400, detail="task is too short")
        try:
            get_scenario(req.scenario)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        policy = Policy(
            quality=req.quality,
            reliability=req.reliability,
            latency=req.latency,
            cost=req.cost,
            verify=req.verify,
            max_attempts=req.max_attempts,
        )
        try:
            result = rt.run_task(task, scenario_name=req.scenario, seed=req.seed, policy=policy)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        payload = {
            "result": jsonable(result),
            "network": _network_payload(),
        }
        return JSONResponse(payload)

    @app.get("/api/ledger")
    def ledger(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
        verification = rt.ledger.verify()
        return {
            "length": len(rt.ledger.records),
            "head_hash": rt.ledger.head_hash(),
            "verification": verification.to_dict(),
            "records": rt.ledger.recent(limit),
        }

    @app.post("/api/ledger/verify")
    def ledger_verify() -> dict[str, Any]:
        return {
            "verification": rt.ledger.verify().to_dict(),
            "length": len(rt.ledger.records),
            "head_hash": rt.ledger.head_hash(),
        }

    @app.post("/api/reset")
    def reset() -> dict[str, Any]:
        rt.reset()
        return {"ok": True, "network": _network_payload()}

    if WEB_DIR.exists():
        app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")

    return app


app = create_app()
