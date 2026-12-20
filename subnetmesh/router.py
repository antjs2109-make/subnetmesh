"""Dynamic router: multi-objective endpoint scoring, circuit breaker and trust state."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from subnetmesh.catalog import (
    CIRCUIT_COOLDOWN_CALLS,
    CIRCUIT_FAILURE_THRESHOLD,
    COST_SCALE_TAO,
    DISSENT_TRUST_FACTOR,
    EWMA_ALPHA,
    LATENCY_EWMA_ALPHA,
    LATENCY_SCALE_MS,
    OUTLIER_TRUST_FACTOR,
    QUARANTINE_TRUST,
    TRUST_RECOVERY,
    VERIFIER_TRUST_RECOVERY,
)
from subnetmesh.models import Candidate, Capability, Policy, SubnetSpec


@dataclass
class EndpointState:
    uid: int
    success_ewma: float
    latency_ewma_ms: float
    calls: int = 0
    failures: int = 0
    last_status: str = "idle"
    last_latency_ms: float = 0.0


@dataclass
class SubnetState:
    netuid: int
    trust: float = 1.0
    quarantined: bool = False
    consecutive_failures: int = 0
    breaker_open: bool = False
    breaker_reopen_at: int = 0
    calls: int = 0
    successes: int = 0
    outliers_flagged: int = 0
    dissents_flagged: int = 0
    last_status: str = "idle"
    endpoints: dict[int, EndpointState] = field(default_factory=dict)


class RuntimeState:
    """Mutable network knowledge accumulated across calls (reliability, breaker, trust)."""

    def __init__(self, catalog: tuple[SubnetSpec, ...]) -> None:
        self.catalog = catalog
        self.route_clock = 0
        self.subnets: dict[int, SubnetState] = {}
        self._init_state()

    def _init_state(self) -> None:
        self.subnets = {}
        self.route_clock = 0
        for subnet in self.catalog:
            eps = {
                ep.uid: EndpointState(
                    uid=ep.uid,
                    success_ewma=ep.reliability,
                    latency_ewma_ms=float(subnet.base_latency_ms) * ep.latency_mult,
                )
                for ep in subnet.endpoints
            }
            self.subnets[subnet.netuid] = SubnetState(netuid=subnet.netuid, endpoints=eps)

    def reset(self) -> None:
        self._init_state()

    # -- call outcomes -----------------------------------------------------
    def record_success(self, netuid: int, uid: int, latency_ms: float) -> None:
        ss = self.subnets[netuid]
        es = ss.endpoints[uid]
        es.calls += 1
        es.success_ewma = (1 - EWMA_ALPHA) * es.success_ewma + EWMA_ALPHA * 1.0
        es.latency_ewma_ms = (1 - LATENCY_EWMA_ALPHA) * es.latency_ewma_ms + LATENCY_EWMA_ALPHA * latency_ms
        es.last_status = "ok"
        es.last_latency_ms = latency_ms
        ss.calls += 1
        ss.successes += 1
        ss.consecutive_failures = 0
        ss.breaker_open = False
        ss.last_status = "ok"

    def record_failure(self, netuid: int, uid: int, latency_ms: float, status: str) -> None:
        ss = self.subnets[netuid]
        es = ss.endpoints[uid]
        es.calls += 1
        es.failures += 1
        es.success_ewma = (1 - EWMA_ALPHA) * es.success_ewma
        es.last_status = status
        es.last_latency_ms = latency_ms
        ss.calls += 1
        ss.consecutive_failures += 1
        ss.last_status = status
        if ss.consecutive_failures >= CIRCUIT_FAILURE_THRESHOLD:
            ss.breaker_open = True
            ss.breaker_reopen_at = self.route_clock + CIRCUIT_COOLDOWN_CALLS

    # -- trust -------------------------------------------------------------
    def record_outlier(self, netuid: int) -> tuple[float, float, bool]:
        ss = self.subnets[netuid]
        before = ss.trust
        ss.outliers_flagged += 1
        ss.trust = max(0.05, ss.trust * OUTLIER_TRUST_FACTOR)
        if ss.trust <= QUARANTINE_TRUST:
            ss.quarantined = True
        return before, ss.trust, ss.quarantined

    def record_dissent(self, netuid: int) -> tuple[float, float, bool]:
        ss = self.subnets[netuid]
        before = ss.trust
        ss.dissents_flagged += 1
        ss.trust = max(0.05, ss.trust * DISSENT_TRUST_FACTOR)
        if ss.trust <= QUARANTINE_TRUST:
            ss.quarantined = True
        return before, ss.trust, ss.quarantined

    def record_agreement(self, netuid: int, *, as_verifier: bool = False) -> float:
        ss = self.subnets[netuid]
        if not ss.quarantined:
            step = VERIFIER_TRUST_RECOVERY if as_verifier else TRUST_RECOVERY
            ss.trust = min(1.0, ss.trust + step)
        return ss.trust

    # -- read helpers ------------------------------------------------------
    def breaker_state(self, netuid: int) -> str:
        ss = self.subnets[netuid]
        if not ss.breaker_open:
            return "closed"
        return "half_open" if self.route_clock >= ss.breaker_reopen_at else "open"

    def snapshot(self, catalog: tuple[SubnetSpec, ...]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for subnet in catalog:
            ss = self.subnets[subnet.netuid]
            out.append(
                {
                    "netuid": subnet.netuid,
                    "name": subnet.name,
                    "role": subnet.role,
                    "source": subnet.source,
                    "capabilities": {c.value: round(subnet.capabilities[c], 3) for c in Capability},
                    "base_latency_ms": subnet.base_latency_ms,
                    "cost_tao": subnet.cost_tao,
                    "trust": round(ss.trust, 3),
                    "quarantined": ss.quarantined,
                    "breaker": self.breaker_state(subnet.netuid),
                    "calls": ss.calls,
                    "successes": ss.successes,
                    "outliers_flagged": ss.outliers_flagged,
                    "dissents_flagged": ss.dissents_flagged,
                    "last_status": ss.last_status,
                    "endpoints": [
                        {
                            "uid": es.uid,
                            "reliability_ewma": round(es.success_ewma, 3),
                            "latency_ewma_ms": round(es.latency_ewma_ms, 1),
                            "calls": es.calls,
                            "failures": es.failures,
                            "last_status": es.last_status,
                            "last_latency_ms": round(es.last_latency_ms, 1),
                        }
                        for es in (ss.endpoints[ep.uid] for ep in subnet.endpoints)
                    ],
                }
            )
        return out


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class Router:
    """Ranks (subnet, endpoint) candidates for a capability under a policy."""

    def __init__(self, catalog: tuple[SubnetSpec, ...], state: RuntimeState) -> None:
        self.catalog = catalog
        self.state = state

    def rank(self, capability: Capability, policy: Policy) -> list[Candidate]:
        self.state.route_clock += 1
        clock = self.state.route_clock
        weights = policy.normalized_weights()
        wq, wr, wl, wc = (
            weights["quality"],
            weights["reliability"],
            weights["latency"],
            weights["cost"],
        )
        candidates: list[Candidate] = []
        for subnet in self.catalog:
            base_q = subnet.capabilities.get(capability, 0.0)
            ss = self.state.subnets[subnet.netuid]
            subnet_excluded: str | None = None
            probe_uid: int | None = None
            if ss.quarantined:
                subnet_excluded = "quarantined"
            elif ss.breaker_open:
                if clock < ss.breaker_reopen_at:
                    subnet_excluded = "circuit_open"
                else:
                    # half-open: only the most reliable endpoint may probe
                    probe_uid = max(
                        subnet.endpoints, key=lambda e: ss.endpoints[e.uid].success_ewma
                    ).uid
            for ep in subnet.endpoints:
                es = ss.endpoints[ep.uid]
                q_raw = _clamp(base_q + ep.quality_delta, 0.0, 1.0)
                quality = q_raw * ss.trust
                reliability = es.success_ewma
                exp_latency = es.latency_ewma_ms
                exp_cost = subnet.cost_tao * ep.cost_mult
                lat_score = 1.0 - min(exp_latency / LATENCY_SCALE_MS, 1.0)
                cost_score = 1.0 - min(exp_cost / COST_SCALE_TAO, 1.0)
                score = wq * quality + wr * reliability + wl * lat_score + wc * cost_score
                excluded = subnet_excluded
                if excluded is None and probe_uid is not None and ep.uid != probe_uid:
                    excluded = "circuit_open"
                candidates.append(
                    Candidate(
                        netuid=subnet.netuid,
                        subnet_name=subnet.name,
                        uid=ep.uid,
                        score=score,
                        quality=quality,
                        reliability=reliability,
                        latency_score=lat_score,
                        cost_score=cost_score,
                        expected_latency_ms=exp_latency,
                        expected_cost_tao=exp_cost,
                        trust=ss.trust,
                        excluded=excluded,
                    )
                )
        candidates.sort(key=lambda c: (c.excluded is not None, -c.score, c.netuid, c.uid))
        return candidates
