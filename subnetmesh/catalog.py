"""Modeled subnet catalog, scenarios, sample tasks and tuning constants.

Subnet identities (netuid / name / role) follow public subnet directories as of
December 2026.  The capability priors, latency, cost and miner reliability numbers
are *pattern-modeled priors* for the offline deterministic simulator — they are not
live metagraph measurements.  See README "What is simulated vs real".
"""

from __future__ import annotations

from subnetmesh.models import Capability, EndpointSpec, Scenario, ScenarioName, SubnetSpec

VERSION = "1.0.0"
APP_NAME = "SubnetMesh"

# --- Scoring / verification constants -------------------------------------
LATENCY_SCALE_MS = 1500.0
COST_SCALE_TAO = 0.025
GROUND_TRUTH_CLAIMS = 12
AGREEMENT_THRESHOLD = 0.40
CIRCUIT_FAILURE_THRESHOLD = 2
CIRCUIT_COOLDOWN_CALLS = 3
OUTLIER_TRUST_FACTOR = 0.35
DISSENT_TRUST_FACTOR = 0.50
DISSENT_FABRICATION_FLOOR = 0.20  # similarity to adopted below this = fabricated, not noise
QUARANTINE_TRUST = 0.25
TRUST_RECOVERY = 0.03
VERIFIER_TRUST_RECOVERY = 0.02
EWMA_ALPHA = 0.30
LATENCY_EWMA_ALPHA = 0.40
BASE_TIMESTAMP_ISO = "2026-12-21T00:00:00+00:00"

# Default miner endpoints modeled per subnet (3 miners: strong / mid / tail).
def _endpoints(offset: int) -> tuple[EndpointSpec, ...]:
    return (
        EndpointSpec(uid=offset + 3, reliability=0.98, latency_mult=0.95, quality_delta=0.03, cost_mult=1.00),
        EndpointSpec(uid=offset + 17, reliability=0.94, latency_mult=1.00, quality_delta=0.00, cost_mult=1.00),
        EndpointSpec(uid=offset + 41, reliability=0.86, latency_mult=1.25, quality_delta=-0.07, cost_mult=0.90),
    )


SUBNETS: tuple[SubnetSpec, ...] = (
    SubnetSpec(
        netuid=64,
        name="Chutes",
        role="Serverless inference & compute",
        capabilities={
            Capability.SEARCH: 0.48,
            Capability.REASON: 0.86,
            Capability.GENERATE: 0.85,
            Capability.VERIFY: 0.70,
            Capability.SCORE: 0.52,
        },
        base_latency_ms=280,
        cost_tao=0.006,
        endpoints=_endpoints(1),
        source="Public directory: serverless AI compute / inference APIs (Rayon Labs).",
    ),
    SubnetSpec(
        netuid=53,
        name="engy",
        role="Verified frontier inference",
        capabilities={
            Capability.SEARCH: 0.52,
            Capability.REASON: 0.88,
            Capability.GENERATE: 0.82,
            Capability.VERIFY: 0.76,
            Capability.SCORE: 0.60,
        },
        base_latency_ms=380,
        cost_tao=0.012,
        endpoints=_endpoints(2),
        source="Public directory: verified inference for frontier open models.",
    ),
    SubnetSpec(
        netuid=4,
        name="Targon",
        role="Compute marketplace & inference",
        capabilities={
            Capability.SEARCH: 0.50,
            Capability.REASON: 0.90,
            Capability.GENERATE: 0.78,
            Capability.VERIFY: 0.72,
            Capability.SCORE: 0.55,
        },
        base_latency_ms=480,
        cost_tao=0.020,
        endpoints=_endpoints(3),
        source="Public directory: incentivized compute marketplace (Targon VM).",
    ),
    SubnetSpec(
        netuid=1,
        name="Text Prompting",
        role="Prompt generation & reasoning",
        capabilities={
            Capability.SEARCH: 0.55,
            Capability.REASON: 0.82,
            Capability.GENERATE: 0.88,
            Capability.VERIFY: 0.66,
            Capability.SCORE: 0.50,
        },
        base_latency_ms=760,
        cost_tao=0.010,
        endpoints=_endpoints(4),
        source="Public directory: conversational text prompting subnet (Macrocosmos).",
    ),
    SubnetSpec(
        netuid=22,
        name="Desearch",
        role="Decentralized search",
        capabilities={
            Capability.SEARCH: 0.88,
            Capability.REASON: 0.55,
            Capability.GENERATE: 0.50,
            Capability.VERIFY: 0.62,
            Capability.SCORE: 0.50,
        },
        base_latency_ms=820,
        cost_tao=0.007,
        endpoints=_endpoints(5),
        source="Public directory: decentralized web/social search engine (Datura AI).",
    ),
    SubnetSpec(
        netuid=13,
        name="Data Universe",
        role="Web & social data collection",
        capabilities={
            Capability.SEARCH: 0.80,
            Capability.REASON: 0.48,
            Capability.GENERATE: 0.45,
            Capability.VERIFY: 0.58,
            Capability.SCORE: 0.56,
        },
        base_latency_ms=640,
        cost_tao=0.005,
        endpoints=_endpoints(6),
        source="Public directory: large-scale data collection / scraping.",
    ),
    SubnetSpec(
        netuid=18,
        name="Zeus",
        role="Forecasting & prediction",
        capabilities={
            Capability.SEARCH: 0.42,
            Capability.REASON: 0.55,
            Capability.GENERATE: 0.40,
            Capability.VERIFY: 0.66,
            Capability.SCORE: 0.86,
        },
        base_latency_ms=520,
        cost_tao=0.008,
        endpoints=_endpoints(7),
        source="Public directory: weather forecasting / prediction markets.",
    ),
    SubnetSpec(
        netuid=44,
        name="Score",
        role="Scoring & calibrated verification",
        capabilities={
            Capability.SEARCH: 0.46,
            Capability.REASON: 0.52,
            Capability.GENERATE: 0.40,
            Capability.VERIFY: 0.82,
            Capability.SCORE: 0.88,
        },
        base_latency_ms=420,
        cost_tao=0.006,
        endpoints=_endpoints(8),
        source="Public directory: scored predictions / camera intelligence.",
    ),
)

SCENARIOS: dict[ScenarioName, Scenario] = {
    ScenarioName.CALM: Scenario(
        name=ScenarioName.CALM,
        label="Calm",
        description="Normal network: all modeled subnets responsive and honest.",
    ),
    ScenarioName.DEGRADED: Scenario(
        name=ScenarioName.DEGRADED,
        label="Degraded latency",
        description="Search and inference subnets (SN22, SN64, SN4) slow down 2.5–4×; routing should drift to faster alternatives.",
        latency_factor={22: 3.5, 64: 4.0, 4: 2.5},
        reliability_factor=0.92,
    ),
    ScenarioName.OUTAGE: Scenario(
        name=ScenarioName.OUTAGE,
        label="Outage (SN64 down)",
        description="SN64 (Chutes) is unreachable. Fallback and the circuit breaker must keep tasks flowing.",
        down_netuids=frozenset({64}),
    ),
    ScenarioName.ADVERSARIAL: Scenario(
        name=ScenarioName.ADVERSARIAL,
        label="Adversarial (SN4 + SN64 poisoned)",
        description="Two top inference subnets serve fabricated claims. Cross-subnet verification must catch and replace them.",
        poisoned_netuids=frozenset({4, 64}),
    ),
}

SAMPLE_TASKS: tuple[dict[str, str], ...] = (
    {
        "id": "search-brief",
        "label": "Research brief",
        "text": "Research the latest Bittensor inference subnet costs and summarize them in a one-page procurement brief.",
    },
    {
        "id": "compare-ko",
        "label": "비교·추천 (KO)",
        "text": "SN1·SN4·SN64 추론 비용과 지연을 비교하고 우리 팀에 맞는 서브넷을 추천해줘.",
    },
    {
        "id": "risk-score",
        "label": "Risk & forecast",
        "text": "Score the risk that a single operator dominates a subnet's UID slots and forecast the 2027 impact.",
    },
    {
        "id": "explain",
        "label": "Explain",
        "text": "Explain how multi-subnet routing with fallback reduces single-subnet outage risk for AI agents.",
    },
)


def get_subnet_catalog() -> tuple[SubnetSpec, ...]:
    return SUBNETS


def get_scenario(name: str) -> Scenario:
    try:
        return SCENARIOS[ScenarioName(name)]
    except KeyError as exc:  # pragma: no cover - defensive
        raise ValueError(f"unknown scenario: {name}") from exc
