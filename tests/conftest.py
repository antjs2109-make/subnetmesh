"""Shared helpers for SubnetMesh tests."""

from __future__ import annotations

from subnetmesh.models import AttemptStatus, Capability, SubnetResponse


def make_response(
    netuid: int,
    claims: list[str],
    *,
    uid: int = 1,
    capability: Capability = Capability.REASON,
    status: AttemptStatus = AttemptStatus.OK,
    quality: float = 0.85,
    role: str = "verifier",
    latency_ms: float = 100.0,
    cost_tao: float = 0.01,
    error: str | None = None,
) -> SubnetResponse:
    return SubnetResponse(
        netuid=netuid,
        subnet_name=f"SN{netuid}",
        uid=uid,
        capability=capability,
        status=status,
        claims=list(claims),
        text=" ".join(claims),
        latency_ms=latency_ms,
        cost_tao=cost_tao,
        quality=quality,
        error=error,
        role=role,
    )


def gt(n: int = 12, prefix: str = "C") -> list[str]:
    return [f"{prefix}{i}" for i in range(n)]
