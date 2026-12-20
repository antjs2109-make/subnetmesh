from __future__ import annotations

from fastapi.testclient import TestClient

from subnetmesh.api import create_app
from subnetmesh.orchestrator import Orchestrator

TASK = "Research the latest Bittensor inference subnet costs and summarize them in a one-page procurement brief."


def _client() -> TestClient:
    return TestClient(create_app(Orchestrator()))


def test_health_and_meta() -> None:
    client = _client()
    health = client.get("/api/health").json()
    assert health == {"ok": True, "name": "SubnetMesh", "version": "1.0.0", "mode": "simulator"}
    meta = client.get("/api/meta").json()
    assert len(meta["subnets"]) == 8
    assert [s["name"] for s in meta["scenarios"]] == ["calm", "degraded", "outage", "adversarial"]
    assert len(meta["sample_tasks"]) >= 3
    assert meta["defaults"]["verify"] is True
    assert meta["thresholds"]["agreement"] == 0.4


def test_static_console_assets_are_served() -> None:
    client = _client()
    index = client.get("/")
    assert index.status_code == 200
    assert "SubnetMesh" in index.text
    assert "app.js" in index.text
    assert client.get("/app.js").status_code == 200
    assert client.get("/styles.css").status_code == 200


def test_network_initial_snapshot() -> None:
    client = _client()
    network = client.get("/api/network").json()
    assert network["mode"] == "simulator"
    assert len(network["subnets"]) == 8
    assert network["ledger"]["length"] == 0
    assert all(s["trust"] == 1.0 and s["breaker"] == "closed" for s in network["subnets"])


def test_run_calm_returns_result_and_updated_network() -> None:
    client = _client()
    resp = client.post("/api/run", json={"task": TASK, "scenario": "calm", "seed": 1})
    assert resp.status_code == 200
    body = resp.json()
    result = body["result"]
    assert result["task"].startswith("Research")
    assert result["scenario"] == "calm"
    assert [s["capability"] for s in result["steps"]] == ["search", "reason", "verify", "generate"]
    assert result["summary"]["verified_steps"] == 4
    assert body["network"]["ledger"]["length"] == 4
    assert body["network"]["ledger"]["valid"] is True
    assert any(s["calls"] > 0 for s in body["network"]["subnets"])


def test_run_adversarial_replaces_poisoned_primary() -> None:
    client = _client()
    resp = client.post("/api/run", json={"task": TASK, "scenario": "adversarial", "seed": 1})
    assert resp.status_code == 200
    result = resp.json()["result"]
    reason = next(s for s in result["steps"] if s["capability"] == "reason")
    assert reason["verification"]["verdict"] == "REPLACED"
    assert reason["verification"]["outlier_netuid"] == 64
    assert reason["adopted"]["netuid"] != 64
    assert 64 in result["summary"]["outliers_flagged"]


def test_run_with_verification_disabled() -> None:
    client = _client()
    resp = client.post("/api/run", json={"task": TASK, "scenario": "calm", "seed": 1, "verify": False})
    assert resp.status_code == 200
    result = resp.json()["result"]
    assert all(s["verification"] is None for s in result["steps"])
    assert result["summary"]["verified_steps"] == 0


def test_policy_weights_are_echoed() -> None:
    client = _client()
    payload = {"task": TASK, "scenario": "calm", "seed": 1, "quality": 0.1, "latency": 0.1, "cost": 0.8}
    result = client.post("/api/run", json=payload).json()["result"]
    assert result["policy"]["quality"] == 0.1
    assert result["policy"]["cost"] == 0.8
    weights = result["policy"]["weights"]
    assert abs(weights["cost"] - 0.8 / 1.15) < 1e-9
    assert abs(weights["quality"] - 0.1 / 1.15) < 1e-9


def test_invalid_scenario_returns_400() -> None:
    client = _client()
    resp = client.post("/api/run", json={"task": TASK, "scenario": "meteor"})
    assert resp.status_code == 400


def test_short_or_blank_task_is_rejected() -> None:
    client = _client()
    assert client.post("/api/run", json={"task": "hi"}).status_code == 422
    assert client.post("/api/run", json={"task": "   "}).status_code in (400, 422)


def test_bad_field_values_are_rejected_by_validation() -> None:
    client = _client()
    assert client.post("/api/run", json={"task": TASK, "quality": 5}).status_code == 422
    assert client.post("/api/run", json={"task": TASK, "seed": -1}).status_code == 422
    assert client.post("/api/run", json={"task": TASK, "max_attempts": 99}).status_code == 422


def test_ledger_and_verify_endpoints() -> None:
    client = _client()
    client.post("/api/run", json={"task": TASK, "scenario": "calm", "seed": 1})
    ledger = client.get("/api/ledger?limit=10").json()
    assert ledger["length"] == 4
    assert len(ledger["records"]) == 4
    assert ledger["verification"]["valid"] is True
    first = ledger["records"][0]
    assert first["seq"] == 1
    assert "verification" in first["payload"]
    verify = client.post("/api/ledger/verify").json()
    assert verify["verification"]["valid"] is True
    assert verify["length"] == 4


def test_two_runs_append_to_the_same_chain() -> None:
    client = _client()
    client.post("/api/run", json={"task": TASK, "scenario": "calm", "seed": 1})
    client.post("/api/run", json={"task": "Explain fallback routing", "scenario": "outage", "seed": 2})
    ledger = client.get("/api/ledger?limit=100").json()
    assert ledger["length"] == 7
    assert ledger["verification"]["valid"] is True
    assert [r["seq"] for r in ledger["records"]] == list(range(1, 8))


def test_reset_clears_everything() -> None:
    client = _client()
    client.post("/api/run", json={"task": TASK, "scenario": "adversarial", "seed": 1})
    resp = client.post("/api/reset")
    assert resp.status_code == 200
    network = resp.json()["network"]
    assert network["ledger"]["length"] == 0
    assert all(s["trust"] == 1.0 for s in network["subnets"])
    assert client.get("/api/ledger").json()["length"] == 0
