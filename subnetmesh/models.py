"""Core data models for SubnetMesh — a multi-subnet agent router and verifier.

Everything here is dependency-free (standard library only) so the package can run
offline without installing FastAPI/uvicorn.  The web console imports this module
through the API layer.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Capability(str, Enum):
    """Commodity a subnet can supply to the agent pipeline."""

    SEARCH = "search"
    REASON = "reason"
    GENERATE = "generate"
    VERIFY = "verify"
    SCORE = "score"


class ScenarioName(str, Enum):
    CALM = "calm"
    DEGRADED = "degraded"
    OUTAGE = "outage"
    ADVERSARIAL = "adversarial"


class Verdict(str, Enum):
    """Outcome of cross-subnet verification for one step."""

    ACCEPTED = "ACCEPTED"  # primary agrees with at least one independent subnet
    REPLACED = "REPLACED"  # primary was outvoted; an independent consensus was adopted
    UNVERIFIED = "UNVERIFIED"  # no verifier answered
    INCONCLUSIVE = "INCONCLUSIVE"  # no agreement even after tie-break


class AttemptStatus(str, Enum):
    OK = "ok"
    ERROR = "error"
    TIMEOUT = "timeout"


@dataclass(frozen=True)
class EndpointSpec:
    """One modeled miner endpoint inside a subnet."""

    uid: int
    reliability: float
    latency_mult: float
    quality_delta: float
    cost_mult: float


@dataclass(frozen=True)
class SubnetSpec:
    """A modeled subnet: its advertised commodity profile and modeled miners.

    ``capabilities`` values are *pattern-modeled* quality priors in [0, 1] derived
    from public subnet descriptions (see README). They are not live measurements.
    """

    netuid: int
    name: str
    role: str
    capabilities: dict[Capability, float]
    base_latency_ms: int
    cost_tao: float
    endpoints: tuple[EndpointSpec, ...]
    source: str


@dataclass
class Policy:
    """Routing policy weights and verification settings."""

    quality: float = 0.50
    reliability: float = 0.15
    latency: float = 0.25
    cost: float = 0.25
    verify: bool = True
    quorum: int = 2
    max_attempts: int = 3
    timeout_ms: int = 4000
    agreement_threshold: float = 0.40

    def normalized_weights(self) -> dict[str, float]:
        raw = {
            "quality": max(0.0, self.quality),
            "reliability": max(0.0, self.reliability),
            "latency": max(0.0, self.latency),
            "cost": max(0.0, self.cost),
        }
        total = sum(raw.values())
        if total <= 0:
            # degenerate input: fall back to a balanced policy
            raw = {"quality": 0.50, "reliability": 0.15, "latency": 0.25, "cost": 0.25}
            total = sum(raw.values())
        return {k: v / total for k, v in raw.items()}

    def to_dict(self) -> dict[str, Any]:
        return {
            "quality": self.quality,
            "reliability": self.reliability,
            "latency": self.latency,
            "cost": self.cost,
            "verify": self.verify,
            "quorum": self.quorum,
            "max_attempts": self.max_attempts,
            "timeout_ms": self.timeout_ms,
            "agreement_threshold": self.agreement_threshold,
            "weights": self.normalized_weights(),
        }


@dataclass(frozen=True)
class Scenario:
    name: ScenarioName
    label: str
    description: str
    latency_factor: dict[int, float] = field(default_factory=dict)
    reliability_factor: float = 1.0
    down_netuids: frozenset[int] = frozenset()
    poisoned_netuids: frozenset[int] = frozenset()

    def latency_mult(self, netuid: int) -> float:
        return self.latency_factor.get(netuid, 1.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name.value,
            "label": self.label,
            "description": self.description,
            # Scenario internals (which subnet is down/poisoned) are intentionally
            # not exposed through the public API; this dict is for docs and tests.
        }


@dataclass(frozen=True)
class StepSpec:
    step_id: str
    index: int
    capability: Capability
    title: str
    objective: str


@dataclass
class SubnetResponse:
    netuid: int
    subnet_name: str
    uid: int
    capability: Capability
    status: AttemptStatus
    claims: list[str]
    text: str
    latency_ms: float
    cost_tao: float
    quality: float
    error: str | None = None
    role: str = "primary"  # primary | verifier | tiebreak

    @property
    def ok(self) -> bool:
        return self.status == AttemptStatus.OK

    def to_dict(self) -> dict[str, Any]:
        return {
            "netuid": self.netuid,
            "subnet_name": self.subnet_name,
            "uid": self.uid,
            "capability": self.capability.value,
            "status": self.status.value,
            "claims": list(self.claims),
            "text": self.text,
            "latency_ms": round(self.latency_ms, 1),
            "cost_tao": round(self.cost_tao, 6),
            "quality": round(self.quality, 3),
            "error": self.error,
            "role": self.role,
        }


@dataclass
class Candidate:
    netuid: int
    subnet_name: str
    uid: int
    score: float
    quality: float
    reliability: float
    latency_score: float
    cost_score: float
    expected_latency_ms: float
    expected_cost_tao: float
    trust: float
    excluded: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "netuid": self.netuid,
            "subnet_name": self.subnet_name,
            "uid": self.uid,
            "score": round(self.score, 4),
            "quality": round(self.quality, 4),
            "reliability": round(self.reliability, 4),
            "latency_score": round(self.latency_score, 4),
            "cost_score": round(self.cost_score, 4),
            "expected_latency_ms": round(self.expected_latency_ms, 1),
            "expected_cost_tao": round(self.expected_cost_tao, 6),
            "trust": round(self.trust, 3),
            "excluded": self.excluded,
        }


@dataclass
class AgreementCheck:
    netuid: int
    subnet_name: str
    uid: int
    role: str
    status: AttemptStatus
    claims: list[str]
    text: str
    latency_ms: float
    cost_tao: float
    quality: float
    similarity_to_primary: float
    similarity_to_adopted: float
    agrees_with_adopted: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "netuid": self.netuid,
            "subnet_name": self.subnet_name,
            "uid": self.uid,
            "role": self.role,
            "status": self.status.value,
            "claims": list(self.claims),
            "text": self.text,
            "latency_ms": round(self.latency_ms, 1),
            "cost_tao": round(self.cost_tao, 6),
            "quality": round(self.quality, 3),
            "similarity_to_primary": round(self.similarity_to_primary, 4),
            "similarity_to_adopted": round(self.similarity_to_adopted, 4),
            "agrees_with_adopted": self.agrees_with_adopted,
        }


@dataclass
class VerificationResult:
    verdict: Verdict
    support: int
    total_checked: int
    confidence: float
    threshold: float
    checks: list[AgreementCheck]
    adopted: SubnetResponse
    outlier_netuid: int | None
    dissent_netuids: list[int]
    notes: list[str]
    primary_similarity_to_adopted: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict.value,
            "support": self.support,
            "total_checked": self.total_checked,
            "confidence": round(self.confidence, 4),
            "threshold": self.threshold,
            "checks": [c.to_dict() for c in self.checks],
            "adopted": self.adopted.to_dict(),
            "outlier_netuid": self.outlier_netuid,
            "dissent_netuids": list(self.dissent_netuids),
            "notes": list(self.notes),
            "primary_similarity_to_adopted": round(self.primary_similarity_to_adopted, 4),
        }


@dataclass
class StepResult:
    step_id: str
    index: int
    capability: str
    title: str
    objective: str
    candidates: list[Candidate]
    primary: SubnetResponse | None
    attempts: list[SubnetResponse]
    verification: VerificationResult | None
    adopted: SubnetResponse | None
    ledger_seq: int
    ledger_hash: str
    step_latency_ms: float
    step_cost_tao: float
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "index": self.index,
            "capability": self.capability,
            "title": self.title,
            "objective": self.objective,
            "candidates": [c.to_dict() for c in self.candidates],
            "primary": self.primary.to_dict() if self.primary else None,
            "attempts": [a.to_dict() for a in self.attempts],
            "verification": self.verification.to_dict() if self.verification else None,
            "adopted": self.adopted.to_dict() if self.adopted else None,
            "ledger_seq": self.ledger_seq,
            "ledger_hash": self.ledger_hash,
            "step_latency_ms": round(self.step_latency_ms, 1),
            "step_cost_tao": round(self.step_cost_tao, 6),
            "error": self.error,
        }


@dataclass
class TaskResult:
    task_id: str
    task: str
    scenario: str
    seed: int
    policy: dict[str, Any]
    plan: list[dict[str, Any]]
    steps: list[StepResult]
    summary: dict[str, Any]
    ledger_head: str

    def to_dict(self) -> dict[str, Any]:
        return jsonable(self)


def jsonable(value: Any) -> Any:
    """Recursively convert dataclasses/enums/tuples into JSON-friendly values."""
    if isinstance(value, Enum):
        return value.value
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: jsonable(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [jsonable(v) for v in value]
    return value
