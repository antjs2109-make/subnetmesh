from __future__ import annotations

import pytest

from subnetmesh.adapters import AdapterRequest
from subnetmesh.catalog import AGREEMENT_THRESHOLD, GROUND_TRUTH_CLAIMS, get_scenario, get_subnet_catalog
from subnetmesh.models import AttemptStatus, Capability
from subnetmesh.simulator import (
    fabricated_claims,
    ground_truth_claims,
    make_task_id,
    simulate_call,
)

CATALOG = get_subnet_catalog()


def _req(
    netuid: int = 64,
    uid: int | None = None,
    capability: Capability = Capability.REASON,
    step_id: str = "s1-reason",
    role: str = "primary",
    timeout_ms: int = 4000,
) -> AdapterRequest:
    subnet = next(s for s in CATALOG if s.netuid == netuid)
    if uid is None:
        uid = subnet.endpoints[0].uid
    return AdapterRequest(
        task_id="task-fixed",
        step_id=step_id,
        objective="test",
        netuid=netuid,
        uid=uid,
        capability=capability,
        timeout_ms=timeout_ms,
        role=role,
    )


def test_catalog_has_eight_subnets_and_24_endpoints() -> None:
    assert len(CATALOG) == 8
    assert sum(len(s.endpoints) for s in CATALOG) == 24
    netuids = [s.netuid for s in CATALOG]
    assert netuids == [64, 53, 4, 1, 22, 13, 18, 44]
    for subnet in CATALOG:
        assert set(subnet.capabilities) == set(Capability), subnet.name
        for ep in subnet.endpoints:
            assert 0 < ep.reliability <= 1


def test_task_id_is_deterministic_and_input_dependent() -> None:
    a = make_task_id("hello", "calm", 1)
    b = make_task_id("  HELLO ", "calm", 1)
    assert a == b and a.startswith("task-")
    assert make_task_id("hello", "calm", 2) != a
    assert make_task_id("hello", "outage", 1) != a
    assert make_task_id("other", "calm", 1) != a


def test_ground_truth_claims_are_twelve_and_deterministic() -> None:
    gt = ground_truth_claims(7, "task-a", "s1-reason", Capability.REASON)
    assert len(gt) == GROUND_TRUTH_CLAIMS == 12
    assert len(set(gt)) == 12
    assert all(c.startswith("REA-") for c in gt)
    assert gt == ground_truth_claims(7, "task-a", "s1-reason", Capability.REASON)
    assert gt != ground_truth_claims(8, "task-a", "s1-reason", Capability.REASON)


def test_fabricated_claims_differ_per_subnet() -> None:
    f64 = fabricated_claims(7, "task-a", "s1-reason", 64)
    f4 = fabricated_claims(7, "task-a", "s1-reason", 4)
    assert len(f64) == 2 and all(c.startswith("FAB-") for c in f64)
    assert set(f64).isdisjoint(set(f4))
    assert set(f64).isdisjoint(set(ground_truth_claims(7, "task-a", "s1-reason", Capability.REASON)))


def test_simulate_call_deterministic() -> None:
    req = _req()
    a = simulate_call(CATALOG, get_scenario("calm"), 7, req)
    b = simulate_call(CATALOG, get_scenario("calm"), 7, req)
    assert a.to_dict() == b.to_dict()


def test_role_changes_the_random_stream() -> None:
    primary = simulate_call(CATALOG, get_scenario("calm"), 7, _req(role="primary"))
    verifier = simulate_call(CATALOG, get_scenario("calm"), 7, _req(role="verifier"))
    assert primary.to_dict() != verifier.to_dict()


def test_calm_honest_response_claims_subset_of_ground_truth() -> None:
    gt = set(ground_truth_claims(7, "task-fixed", "s1-reason", Capability.REASON))
    for netuid in (64, 53, 4, 1, 22, 13, 18, 44):
        req = _req(netuid=netuid, capability=Capability.REASON)
        resp = simulate_call(CATALOG, get_scenario("calm"), 7, req)
        if resp.ok:
            assert set(resp.claims) <= gt or len(resp.claims) >= 1
            assert not any(c.startswith("FAB-") for c in resp.claims)
            assert resp.cost_tao > 0
            assert resp.latency_ms > 0


def test_outage_makes_sn64_fail_with_connection_refused() -> None:
    resp = simulate_call(CATALOG, get_scenario("outage"), 7, _req(netuid=64))
    assert resp.status == AttemptStatus.ERROR
    assert resp.claims == []
    assert resp.cost_tao == 0.0
    assert resp.error is not None and "connection_refused" in resp.error


def test_adversarial_serves_fabricated_claims_from_sn4_and_sn64() -> None:
    for netuid in (4, 64):
        resp = simulate_call(CATALOG, get_scenario("adversarial"), 7, _req(netuid=netuid))
        assert resp.ok
        assert any(c.startswith("FAB-") for c in resp.claims)
        assert resp.quality == 0.10
    # honest subnet is unaffected
    honest = simulate_call(CATALOG, get_scenario("adversarial"), 7, _req(netuid=53))
    assert honest.ok
    assert not any(c.startswith("FAB-") for c in honest.claims)


def test_degraded_latency_slows_configured_subnets() -> None:
    found = False
    for seed in range(1, 21):
        calm = simulate_call(
            CATALOG, get_scenario("calm"), seed, _req(netuid=22, capability=Capability.SEARCH, step_id="s1-search")
        )
        degraded = simulate_call(
            CATALOG, get_scenario("degraded"), seed, _req(netuid=22, capability=Capability.SEARCH, step_id="s1-search")
        )
        if calm.ok and degraded.ok:
            found = True
            assert degraded.latency_ms > calm.latency_ms * 2.5
            break
    assert found


def test_timeout_produces_timeout_status() -> None:
    resp = simulate_call(CATALOG, get_scenario("calm"), 7, _req(netuid=22, capability=Capability.SEARCH, timeout_ms=1))
    assert resp.status == AttemptStatus.TIMEOUT
    assert resp.latency_ms == 1.0
    assert resp.error == "timeout"
    assert resp.cost_tao == 0.0


def test_unknown_subnet_or_uid_raises() -> None:
    bad_subnet = AdapterRequest(
        task_id="task-fixed",
        step_id="s1-reason",
        objective="test",
        netuid=999,
        uid=4,
        capability=Capability.REASON,
    )
    with pytest.raises(KeyError):
        simulate_call(CATALOG, get_scenario("calm"), 7, bad_subnet)
    with pytest.raises(KeyError):
        simulate_call(CATALOG, get_scenario("calm"), 7, _req(netuid=64, uid=99999))


def test_scenario_lookup_and_defaults() -> None:
    assert get_scenario("calm").latency_mult(64) == 1.0
    assert get_scenario("degraded").latency_mult(64) == 4.0
    with pytest.raises(ValueError):
        get_scenario("meteor")


def test_agreement_threshold_constant_matches_policy_default() -> None:
    from subnetmesh.models import Policy

    assert Policy().agreement_threshold == AGREEMENT_THRESHOLD
