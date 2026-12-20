"""Subnet adapter boundary: deterministic simulator vs. config-gated live HTTP adapter.

The orchestrator only talks to :class:`SubnetAdapter`, so swapping the simulator for
real subnet APIs is a deployment concern, not a code change in routing/verification.
``LiveHttpAdapter`` performs **no network I/O** unless explicitly enabled in its
config; the default runtime always uses ``SimulatedAdapter``.
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from subnetmesh.models import AttemptStatus, Capability, Scenario, SubnetResponse, SubnetSpec
from subnetmesh.simulator import simulate_call


@dataclass(frozen=True)
class AdapterRequest:
    task_id: str
    step_id: str
    objective: str
    netuid: int
    uid: int
    capability: Capability
    timeout_ms: int = 4000
    role: str = "primary"


@runtime_checkable
class SubnetAdapter(Protocol):
    """Anything that can answer a subnet invocation request."""

    def invoke(self, request: AdapterRequest) -> SubnetResponse:  # pragma: no cover - protocol
        ...


class SimulatedAdapter:
    """Offline deterministic adapter backed by :func:`simulate_call`."""

    mode = "simulator"

    def __init__(self, catalog: tuple[SubnetSpec, ...], scenario: Scenario, seed: int) -> None:
        self.catalog = catalog
        self.scenario = scenario
        self.seed = seed

    def invoke(self, request: AdapterRequest) -> SubnetResponse:
        return simulate_call(self.catalog, self.scenario, self.seed, request)


class LiveAdapterDisabled(RuntimeError):
    """Raised when a live adapter is invoked while it is not explicitly enabled."""


@dataclass(frozen=True)
class LiveSubnetConfig:
    netuid: int
    name: str
    base_url: str = ""
    api_key_env: str = "SUBNETMESH_API_KEY"
    enabled: bool = False


HttpTransport = Callable[[str, dict[str, Any], dict[str, str], float], dict[str, Any]]


def _urllib_transport(
    url: str, payload: dict[str, Any], headers: dict[str, str], timeout_s: float
) -> dict[str, Any]:
    """Default JSON-POST transport (only ever reached when a live adapter is enabled)."""
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:  # nosec B310 - explicit opt-in only
        raw = resp.read().decode("utf-8")
    data: Any = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("live subnet response must be a JSON object")
    return dict(data)


class LiveHttpAdapter:
    """Config-gated adapter for a real subnet API following the JSON contract:

    ``POST {base_url}/invoke`` with ``{netuid, uid, capability, objective, task_id,
    step_id}`` → ``{claims: [str], text: str, cost_tao: float, quality: float}``.

    Deployments map each subnet's real endpoint to this contract; the hackathon
    repository ships it disabled and tested with an injected transport so no
    credentials or network calls are required to verify the code path.
    """

    mode = "live"

    def __init__(
        self,
        config: LiveSubnetConfig,
        transport: HttpTransport | None = None,
    ) -> None:
        self.config = config
        self._transport: HttpTransport = transport or _urllib_transport

    def invoke(self, request: AdapterRequest) -> SubnetResponse:
        if not self.config.enabled or not self.config.base_url:
            raise LiveAdapterDisabled(
                "live adapter is disabled; set enabled=True and base_url (SUBNETMESH_LIVE=1) to use it"
            )
        if request.netuid != self.config.netuid:
            raise ValueError(f"adapter for SN{self.config.netuid} cannot serve SN{request.netuid}")
        url = self.config.base_url.rstrip("/") + "/invoke"
        headers = {"Content-Type": "application/json"}
        key = os.environ.get(self.config.api_key_env, "")
        if key:
            headers["Authorization"] = f"Bearer {key}"
        payload: dict[str, Any] = {
            "netuid": request.netuid,
            "uid": request.uid,
            "capability": request.capability.value,
            "objective": request.objective,
            "task_id": request.task_id,
            "step_id": request.step_id,
        }
        started = time.perf_counter()
        try:
            data = self._transport(url, payload, headers, request.timeout_ms / 1000.0)
        except TimeoutError:
            return SubnetResponse(
                netuid=request.netuid,
                subnet_name=self.config.name,
                uid=request.uid,
                capability=request.capability,
                status=AttemptStatus.TIMEOUT,
                claims=[],
                text=f"[SN{request.netuid} {self.config.name} uid {request.uid}] timed out",
                latency_ms=float(request.timeout_ms),
                cost_tao=0.0,
                quality=0.0,
                error="timeout",
                role=request.role,
            )
        except Exception as exc:  # noqa: BLE001 - surfaced as a failed subnet attempt
            latency_ms = (time.perf_counter() - started) * 1000.0
            return SubnetResponse(
                netuid=request.netuid,
                subnet_name=self.config.name,
                uid=request.uid,
                capability=request.capability,
                status=AttemptStatus.ERROR,
                claims=[],
                text=f"[SN{request.netuid} {self.config.name} uid {request.uid}] transport error: {exc}",
                latency_ms=round(latency_ms, 1),
                cost_tao=0.0,
                quality=0.0,
                error=str(exc),
                role=request.role,
            )
        latency_ms = (time.perf_counter() - started) * 1000.0
        raw_claims = data.get("claims", [])
        claims = [str(c) for c in raw_claims] if isinstance(raw_claims, list) else []
        text = str(data.get("text", "")) or " ".join(claims)
        cost = float(data.get("cost_tao", 0.0) or 0.0)
        quality = float(data.get("quality", 0.5) or 0.5)
        return SubnetResponse(
            netuid=request.netuid,
            subnet_name=self.config.name,
            uid=request.uid,
            capability=request.capability,
            status=AttemptStatus.OK,
            claims=claims,
            text=text,
            latency_ms=round(latency_ms, 1),
            cost_tao=round(cost, 6),
            quality=round(quality, 3),
            error=None,
            role=request.role,
        )
