from __future__ import annotations

from subnetmesh.catalog import get_subnet_catalog
from subnetmesh.models import Capability, Policy
from subnetmesh.router import Router, RuntimeState

CATALOG = get_subnet_catalog()


def _router() -> tuple[Router, RuntimeState]:
    state = RuntimeState(CATALOG)
    return Router(CATALOG, state), state


def test_pure_quality_policy_picks_best_capability_subnet() -> None:
    router, _ = _router()
    pure_quality = Policy(quality=1.0, reliability=0.0, latency=0.0, cost=0.0)
    expected = {
        Capability.SEARCH: 22,
        Capability.REASON: 4,
        Capability.GENERATE: 1,
        Capability.VERIFY: 44,
        Capability.SCORE: 44,
    }
    for cap, netuid in expected.items():
        ranked = router.rank(cap, pure_quality)
        assert ranked[0].netuid == netuid, (cap, ranked[0].netuid)


def test_default_policy_prefers_fast_cheap_subnet_for_reason() -> None:
    router, _ = _router()
    ranked = router.rank(Capability.REASON, Policy())
    assert ranked[0].netuid == 64
    assert ranked[0].excluded is None
    assert ranked[0].score > 0


def test_cost_heavy_policy_shifts_away_from_premium_subnet() -> None:
    router, _ = _router()
    quality_heavy = Policy(quality=0.9, reliability=0.05, latency=0.025, cost=0.025)
    cost_heavy = Policy(quality=0.05, reliability=0.05, latency=0.1, cost=0.8)
    q_top = router.rank(Capability.REASON, quality_heavy)[0]
    c_top = router.rank(Capability.REASON, cost_heavy)[0]
    assert q_top.netuid == 4
    assert c_top.expected_cost_tao <= q_top.expected_cost_tao


def test_rank_is_deterministic_and_sorted() -> None:
    router, _ = _router()
    a = [c.to_dict() for c in router.rank(Capability.SEARCH, Policy())]
    b = [c.to_dict() for c in router.rank(Capability.SEARCH, Policy())]
    assert a == b
    ranked = router.rank(Capability.SEARCH, Policy())
    available = [c.score for c in ranked if c.excluded is None]
    assert available == sorted(available, reverse=True)


def test_rank_returns_all_24_endpoints() -> None:
    router, _ = _router()
    ranked = router.rank(Capability.GENERATE, Policy())
    assert len(ranked) == 24
    assert {c.netuid for c in ranked} == {64, 53, 4, 1, 22, 13, 18, 44}


def test_breaker_opens_after_two_failures_and_excludes_subnet() -> None:
    router, state = _router()
    router.rank(Capability.REASON, Policy())  # clock 1
    state.record_failure(64, 4, 100.0, "error")
    assert state.breaker_state(64) == "closed"
    router.rank(Capability.REASON, Policy())  # clock 2
    state.record_failure(64, 4, 100.0, "error")
    assert state.breaker_state(64) == "open"
    ranked = router.rank(Capability.REASON, Policy())  # clock 3
    sn64 = [c for c in ranked if c.netuid == 64]
    assert sn64 and all(c.excluded == "circuit_open" for c in sn64)
    assert ranked[0].netuid != 64


def test_half_open_allows_single_probe_endpoint_after_cooldown() -> None:
    router, state = _router()
    state.route_clock = 0
    state.record_failure(64, 4, 100.0, "error")
    state.record_failure(64, 4, 100.0, "error")
    open_until = state.subnets[64].breaker_reopen_at
    assert open_until == 3
    state.route_clock = open_until - 1
    ranked_open = router.rank(Capability.REASON, Policy())  # clock == open_until -> half-open
    assert state.breaker_state(64) == "half_open"
    sn64 = [c for c in ranked_open if c.netuid == 64]
    allowed = [c for c in sn64 if c.excluded is None]
    assert len(allowed) == 1
    assert allowed[0].uid == 18  # most reliable remaining endpoint
    assert all(c.excluded == "circuit_open" for c in sn64 if c.uid != allowed[0].uid)


def test_success_closes_breaker_and_restores_reliability() -> None:
    router, state = _router()
    state.record_failure(64, 4, 100.0, "error")
    state.record_failure(64, 4, 100.0, "error")
    assert state.subnets[64].breaker_open is True
    state.record_success(64, 4, 250.0)
    assert state.breaker_state(64) == "closed"
    es = state.subnets[64].endpoints[4]
    assert es.failures == 2
    assert es.last_status == "ok"
    assert es.success_ewma > 0


def test_outlier_trust_demotes_then_quarantines() -> None:
    router, state = _router()
    before, after, quarantined = state.record_outlier(64)
    assert before == 1.0
    assert abs(after - 0.35) < 1e-9
    assert quarantined is False
    ranked = router.rank(Capability.REASON, Policy())
    assert ranked[0].netuid != 64  # demoted below honest subnets
    _, after2, quarantined2 = state.record_outlier(64)
    assert after2 <= 0.25 and quarantined2 is True
    ranked2 = router.rank(Capability.REASON, Policy())
    sn64 = [c for c in ranked2 if c.netuid == 64]
    assert all(c.excluded == "quarantined" for c in sn64)


def test_dissent_halves_trust_twice_quarantines() -> None:
    _, state = _router()
    _, after, q1 = state.record_dissent(4)
    assert abs(after - 0.5) < 1e-9 and q1 is False
    _, after2, q2 = state.record_dissent(4)
    assert after2 <= 0.25 and q2 is True


def test_agreement_recovery_caps_at_one_and_skips_quarantined() -> None:
    _, state = _router()
    for _ in range(20):
        trust = state.record_agreement(53)
    assert trust == 1.0
    state.record_outlier(64)
    state.record_outlier(64)
    assert state.subnets[64].quarantined is True
    recovered = state.record_agreement(64)
    assert recovered <= 0.25


def test_snapshot_shape_and_fields() -> None:
    router, state = _router()
    router.rank(Capability.REASON, Policy())
    state.record_success(53, 5, 300.0)
    snap = state.snapshot(CATALOG)
    assert len(snap) == 8
    first = snap[0]
    assert set(first) >= {"netuid", "name", "role", "capabilities", "trust", "quarantined", "breaker", "endpoints"}
    assert len(first["endpoints"]) == 3
    sn53 = next(s for s in snap if s["netuid"] == 53)
    assert sn53["calls"] == 1 and sn53["successes"] == 1


def test_reset_restores_initial_state() -> None:
    _, state = _router()
    state.record_failure(64, 4, 100.0, "error")
    state.record_failure(64, 4, 100.0, "error")
    state.record_outlier(64)
    state.record_outlier(64)
    state.reset()
    assert state.route_clock == 0
    assert state.subnets[64].trust == 1.0
    assert state.subnets[64].quarantined is False
    assert state.subnets[64].breaker_open is False
    assert state.subnets[64].endpoints[4].success_ewma == 0.98
