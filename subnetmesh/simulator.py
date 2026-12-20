"""Deterministic subnet simulator.

All randomness is derived from SHA-256 of (seed, task_id, step_id, netuid, uid), so
a run is fully reproducible without wall-clock time or global RNG state.
"""

from __future__ import annotations

import hashlib
import random
from typing import TYPE_CHECKING

from subnetmesh.catalog import GROUND_TRUTH_CLAIMS
from subnetmesh.models import (
    AttemptStatus,
    Capability,
    Scenario,
    SubnetResponse,
    SubnetSpec,
)

if TYPE_CHECKING:
    from subnetmesh.adapters import AdapterRequest


def _digest(*parts: object) -> str:
    joined = "|".join(str(p) for p in parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def make_task_id(task: str, scenario: str, seed: int) -> str:
    """Stable task identifier (same inputs → same ground truth claims)."""
    return "task-" + _digest(seed, scenario, task.strip().lower())[:10]


def ground_truth_claims(seed: int, task_id: str, step_id: str, capability: Capability) -> list[str]:
    """The four claims a correct answer must cover for this step."""
    digest = _digest(seed, task_id, step_id, "gt")
    prefix = capability.value[:3].upper()
    return [f"{prefix}-{i + 1}:{digest[i * 6 : (i + 1) * 6]}" for i in range(GROUND_TRUTH_CLAIMS)]


def fabricated_claims(seed: int, task_id: str, step_id: str, netuid: int) -> list[str]:
    """Wrong claims served by a poisoned subnet.  Per-subnet so colluding poisoned
    subnets cannot trivially agree with each other."""
    digest = _digest(seed, task_id, step_id, "fabricated", netuid)
    return [f"FAB-{i + 1}:{digest[i * 6 : (i + 1) * 6]}" for i in range(2)]


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _rng(seed: int, request: AdapterRequest, netuid: int, uid: int) -> random.Random:
    material = _digest(seed, request.task_id, request.step_id, netuid, uid, request.role)
    return random.Random(int(material[:16], 16))


def simulate_call(
    catalog: tuple[SubnetSpec, ...],
    scenario: Scenario,
    seed: int,
    request: AdapterRequest,
) -> SubnetResponse:
    subnet = next((s for s in catalog if s.netuid == request.netuid), None)
    if subnet is None:
        raise KeyError(f"unknown subnet {request.netuid}")
    endpoint = next((e for e in subnet.endpoints if e.uid == request.uid), None)
    if endpoint is None:
        raise KeyError(f"unknown endpoint uid {request.uid} in subnet {request.netuid}")

    rng = _rng(seed, request, request.netuid, request.uid)
    cap = request.capability
    name = subnet.name
    base_quality = _clamp(subnet.capabilities[cap] + endpoint.quality_delta, 0.05, 0.99)

    # 1) Availability ------------------------------------------------------
    forced_down = request.netuid in scenario.down_netuids
    reliability = _clamp(endpoint.reliability * scenario.reliability_factor, 0.0, 1.0)
    failed = forced_down or (rng.random() > reliability)
    if failed:
        lat_scale = subnet.base_latency_ms * endpoint.latency_mult * scenario.latency_mult(request.netuid)
        latency = max(35.0, lat_scale * 0.15)
        error = "connection_refused (simulated outage)" if forced_down else "endpoint_error (simulated)"
        return SubnetResponse(
            netuid=request.netuid,
            subnet_name=name,
            uid=request.uid,
            capability=cap,
            status=AttemptStatus.ERROR,
            claims=[],
            text=f"[SN{request.netuid} {name} uid {request.uid}] request failed: {error}",
            latency_ms=latency,
            cost_tao=0.0,
            quality=0.0,
            error=error,
            role=request.role,
        )

    # 2) Latency -----------------------------------------------------------
    jitter = rng.uniform(0.82, 1.22)
    latency = (
        subnet.base_latency_ms
        * endpoint.latency_mult
        * scenario.latency_mult(request.netuid)
        * jitter
    )
    if latency > request.timeout_ms:
        return SubnetResponse(
            netuid=request.netuid,
            subnet_name=name,
            uid=request.uid,
            capability=cap,
            status=AttemptStatus.TIMEOUT,
            claims=[],
            text=f"[SN{request.netuid} {name} uid {request.uid}] timed out after {request.timeout_ms} ms",
            latency_ms=float(request.timeout_ms),
            cost_tao=0.0,
            quality=0.0,
            error="timeout",
            role=request.role,
        )

    # 3) Claims ------------------------------------------------------------
    gt = ground_truth_claims(seed, request.task_id, request.step_id, cap)
    poisoned = request.netuid in scenario.poisoned_netuids
    if poisoned:
        quality = 0.10
        claims = fabricated_claims(seed, request.task_id, request.step_id, request.netuid)
        claims = claims + [c for c in gt if rng.random() < 0.05]
    else:
        quality = base_quality
        claims = [c for c in gt if rng.random() < quality]
        if not claims:  # low-quality draw: still returns one (possibly wrong) claim
            claims = [gt[rng.randrange(len(gt))]]

    cost = subnet.cost_tao * endpoint.cost_mult
    text = f"[SN{request.netuid} {name} · uid {request.uid}] {cap.value}: " + "; ".join(claims)
    return SubnetResponse(
        netuid=request.netuid,
        subnet_name=name,
        uid=request.uid,
        capability=cap,
        status=AttemptStatus.OK,
        claims=claims,
        text=text,
        latency_ms=round(latency, 1),
        cost_tao=round(cost, 6),
        quality=round(quality, 3),
        error=None,
        role=request.role,
    )
