from __future__ import annotations

from typing import Any

import pytest

from subnetmesh.adapters import (
    AdapterRequest,
    LiveAdapterDisabled,
    LiveHttpAdapter,
    LiveSubnetConfig,
    SimulatedAdapter,
    SubnetAdapter,
)
from subnetmesh.catalog import get_scenario, get_subnet_catalog
from subnetmesh.models import AttemptStatus, Capability, SubnetResponse

CATALOG = get_subnet_catalog()


def _request(netuid: int = 64, uid: int = 4, role: str = "primary") -> AdapterRequest:
    return AdapterRequest(
        task_id="task-x",
        step_id="s1-reason",
        objective="analyse",
        netuid=netuid,
        uid=uid,
        capability=Capability.REASON,
        timeout_ms=3000,
        role=role,
    )


def test_simulated_adapter_satisfies_protocol_and_is_deterministic() -> None:
    adapter: SubnetAdapter = SimulatedAdapter(CATALOG, get_scenario("calm"), 5)
    assert isinstance(adapter, SubnetAdapter)
    a = adapter.invoke(_request())
    b = adapter.invoke(_request())
    assert isinstance(a, SubnetResponse)
    assert a.to_dict() == b.to_dict()


def test_disabled_live_adapter_never_calls_transport() -> None:
    calls: list[Any] = []

    def transport(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
        calls.append((url, payload, headers, timeout))
        return {"claims": ["A"], "text": "A"}

    config = LiveSubnetConfig(netuid=64, name="Chutes", base_url="https://example.invalid", enabled=False)
    adapter = LiveHttpAdapter(config, transport=transport)
    with pytest.raises(LiveAdapterDisabled):
        adapter.invoke(_request())
    assert calls == []


def test_enabled_live_adapter_builds_request_and_parses_response(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def transport(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
        captured["url"] = url
        captured["payload"] = payload
        captured["headers"] = headers
        captured["timeout"] = timeout
        return {"claims": ["C1", "C2"], "text": "answer", "cost_tao": 0.004, "quality": 0.9}

    monkeypatch.setenv("SUBNETMESH_TEST_KEY", "placeholder")
    config = LiveSubnetConfig(
        netuid=64,
        name="Chutes",
        base_url="https://adapter.example/",
        api_key_env="SUBNETMESH_TEST_KEY",
        enabled=True,
    )
    adapter = LiveHttpAdapter(config, transport=transport)
    resp = adapter.invoke(_request())
    assert captured["url"] == "https://adapter.example/invoke"
    assert captured["payload"] == {
        "netuid": 64,
        "uid": 4,
        "capability": "reason",
        "objective": "analyse",
        "task_id": "task-x",
        "step_id": "s1-reason",
    }
    assert captured["headers"]["Authorization"] == "Bearer placeholder"
    assert captured["timeout"] == 3.0
    assert resp.status == AttemptStatus.OK
    assert resp.claims == ["C1", "C2"]
    assert resp.cost_tao == 0.004
    assert resp.quality == 0.9
    assert resp.netuid == 64


def test_live_adapter_maps_transport_error_to_error_status() -> None:
    def transport(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
        raise ConnectionError("refused")

    config = LiveSubnetConfig(netuid=64, name="Chutes", base_url="https://x.invalid", enabled=True)
    resp = LiveHttpAdapter(config, transport=transport).invoke(_request())
    assert resp.status == AttemptStatus.ERROR
    assert resp.claims == []
    assert resp.cost_tao == 0.0
    assert resp.error is not None and "refused" in resp.error


def test_live_adapter_maps_timeout() -> None:
    def transport(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
        raise TimeoutError("slow")

    config = LiveSubnetConfig(netuid=64, name="Chutes", base_url="https://x.invalid", enabled=True)
    resp = LiveHttpAdapter(config, transport=transport).invoke(_request())
    assert resp.status == AttemptStatus.TIMEOUT
    assert resp.latency_ms == 3000.0
    assert resp.error == "timeout"


def test_live_adapter_rejects_netuid_mismatch() -> None:
    config = LiveSubnetConfig(netuid=53, name="engy", base_url="https://x.invalid", enabled=True)
    adapter = LiveHttpAdapter(config, transport=lambda *a: {"claims": []})
    with pytest.raises(ValueError):
        adapter.invoke(_request(netuid=64))


def test_live_adapter_missing_base_url_is_disabled() -> None:
    config = LiveSubnetConfig(netuid=64, name="Chutes", base_url="", enabled=True)
    with pytest.raises(LiveAdapterDisabled):
        LiveHttpAdapter(config, transport=lambda *a: {"claims": []}).invoke(_request())
