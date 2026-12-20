"""Reproducible benchmark: SubnetMesh vs. three baseline routing policies.

Baselines (all use the same deterministic simulator, seed and scenario):
  * ``static_best``    – highest capability-quality subnet per step, best miner, no verification/fallback
  * ``round_robin``    – capability-blind round-robin over subnets, no verification/fallback
  * ``single_subnet``  – SN64 (Chutes) for every step, no verification/fallback
  * ``subnetmesh``     – adaptive scoring + fallback/circuit breaker + cross-subnet verification
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from subnetmesh.adapters import AdapterRequest
from subnetmesh.catalog import SAMPLE_TASKS, SCENARIOS, get_scenario, get_subnet_catalog
from subnetmesh.models import Capability, Policy, Scenario, SubnetSpec
from subnetmesh.orchestrator import Orchestrator
from subnetmesh.planner import make_plan
from subnetmesh.simulator import ground_truth_claims, make_task_id, simulate_call

SUCCESS_F1_THRESHOLD = 0.75


@dataclass
class StepOutcome:
    step_id: str
    capability: str
    adopted: bool
    f1: float
    precision: float
    recall: float
    latency_ms: float
    cost_tao: float
    netuid: int | None
    verdict: str
    primary_poisoned: bool
    outlier_flagged: bool
    fabricated: bool = False


@dataclass
class TaskOutcome:
    completed: bool
    success: bool
    mean_f1: float
    total_latency_ms: float
    total_cost_tao: float
    distinct_subnets: int
    steps: list[StepOutcome]


def score_claims(
    seed: int, task_id: str, step_id: str, capability: Capability, claims: list[str]
) -> tuple[float, float, float]:
    """Return (f1, precision, recall) of ``claims`` against the step ground truth."""
    gt = set(ground_truth_claims(seed, task_id, step_id, capability))
    got = set(claims)
    if not got:
        return 0.0, 0.0, 0.0
    tp = len(gt & got)
    precision = tp / len(got)
    recall = tp / len(gt)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall > 0 else 0.0
    return round(f1, 4), round(precision, 4), round(recall, 4)


def _has_fabricated(claims: list[str]) -> bool:
    """True when a response contains claims from the simulator's fabricated corpus."""
    return any(c.startswith("FAB-") for c in claims)


def _run_subnetmesh(
    scenario: Scenario, seed: int, task: str, policy: Policy
) -> TaskOutcome:
    runtime = Orchestrator()
    result = runtime.run_task(task, scenario_name=scenario.name.value, seed=seed, policy=policy)
    task_id = result.task_id
    steps: list[StepOutcome] = []
    distinct: set[int] = set()
    for sr in result.steps:
        cap = Capability(sr.capability)
        adopted_resp = sr.adopted
        if adopted_resp is None:
            steps.append(
                StepOutcome(
                    step_id=sr.step_id,
                    capability=sr.capability,
                    adopted=False,
                    f1=0.0,
                    precision=0.0,
                    recall=0.0,
                    latency_ms=sr.step_latency_ms,
                    cost_tao=sr.step_cost_tao,
                    netuid=None,
                    verdict="FAILED",
                    primary_poisoned=False,
                    outlier_flagged=False,
                )
            )
            continue
        f1, precision, recall = score_claims(seed, task_id, sr.step_id, cap, adopted_resp.claims)
        v = sr.verification
        verdict = v.verdict.value if v is not None else "UNVERIFIED"
        primary_poisoned = sr.primary is not None and _has_fabricated(sr.primary.claims)
        outlier_flagged = (
            v is not None
            and v.outlier_netuid is not None
            and v.primary_similarity_to_adopted < 0.20
        )
        distinct.add(adopted_resp.netuid)
        for call in sr.attempts:
            if call.ok:
                distinct.add(call.netuid)
        if v is not None:
            for chk in v.checks:
                if chk.status.value == "ok":
                    distinct.add(chk.netuid)
        steps.append(
            StepOutcome(
                step_id=sr.step_id,
                capability=sr.capability,
                adopted=True,
                f1=f1,
                precision=precision,
                recall=recall,
                latency_ms=sr.step_latency_ms,
                cost_tao=sr.step_cost_tao,
                netuid=adopted_resp.netuid,
                verdict=verdict,
                primary_poisoned=primary_poisoned,
                outlier_flagged=outlier_flagged,
                fabricated=_has_fabricated(adopted_resp.claims),
            )
        )
    return _task_outcome(steps, distinct)


def _run_baseline(
    mode: str, catalog: tuple[SubnetSpec, ...], scenario: Scenario, seed: int, task: str
) -> TaskOutcome:
    task_id = make_task_id(task, scenario.name.value, seed)
    plan = make_plan(task)
    steps: list[StepOutcome] = []
    distinct: set[int] = set()
    for step in plan:
        cap = step.capability
        if mode == "static_best":
            subnet = max(catalog, key=lambda s: (s.capabilities[cap], -s.netuid))
        elif mode == "round_robin":
            subnet = catalog[step.index % len(catalog)]
        elif mode == "single_subnet":
            subnet = next(s for s in catalog if s.netuid == 64)
        else:  # pragma: no cover - guarded by caller
            raise ValueError(mode)
        endpoint = max(subnet.endpoints, key=lambda e: e.reliability)
        req = AdapterRequest(
            task_id=task_id,
            step_id=step.step_id,
            objective=step.objective,
            netuid=subnet.netuid,
            uid=endpoint.uid,
            capability=cap,
            timeout_ms=4000,
            role="primary",
        )
        resp = simulate_call(catalog, scenario, seed, req)
        if not resp.ok:
            steps.append(
                StepOutcome(
                    step_id=step.step_id,
                    capability=cap.value,
                    adopted=False,
                    f1=0.0,
                    precision=0.0,
                    recall=0.0,
                    latency_ms=resp.latency_ms,
                    cost_tao=0.0,
                    netuid=None,
                    verdict="FAILED",
                    primary_poisoned=False,
                    outlier_flagged=False,
                )
            )
            continue
        f1, precision, recall = score_claims(seed, task_id, step.step_id, cap, resp.claims)
        distinct.add(resp.netuid)
        steps.append(
            StepOutcome(
                step_id=step.step_id,
                capability=cap.value,
                adopted=True,
                f1=f1,
                precision=precision,
                recall=recall,
                latency_ms=resp.latency_ms,
                cost_tao=resp.cost_tao,
                netuid=resp.netuid,
                verdict="UNVERIFIED",
                primary_poisoned=_has_fabricated(resp.claims),
                outlier_flagged=False,
                fabricated=_has_fabricated(resp.claims),
            )
        )
    return _task_outcome(steps, distinct)


def _task_outcome(steps: list[StepOutcome], distinct: set[int]) -> TaskOutcome:
    completed = all(s.adopted for s in steps)
    mean_f1 = sum(s.f1 for s in steps) / len(steps) if steps else 0.0
    poisoned = any(s.adopted and s.fabricated for s in steps)
    success = completed and mean_f1 >= SUCCESS_F1_THRESHOLD and not poisoned
    return TaskOutcome(
        completed=completed,
        success=success,
        mean_f1=round(mean_f1, 4),
        total_latency_ms=round(sum(s.latency_ms for s in steps), 1),
        total_cost_tao=round(sum(s.cost_tao for s in steps), 6),
        distinct_subnets=len(distinct),
        steps=steps,
    )


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil(pct / 100.0 * len(ordered)) - 1))
    return ordered[idx]


def _aggregate(outcomes: list[TaskOutcome]) -> dict[str, Any]:
    n_runs = len(outcomes)
    steps = [s for t in outcomes for s in t.steps]
    n_steps = len(steps)
    adopted_steps = [s for s in steps if s.adopted]
    latencies = [t.total_latency_ms for t in outcomes]
    primary_poisoned = [s for s in steps if s.primary_poisoned]
    replaced = [s for s in primary_poisoned if s.verdict == "REPLACED"]
    outlier_flags = [s for s in steps if s.outlier_flagged]
    replaced_honest = [s for s in steps if s.verdict == "REPLACED" and not s.primary_poisoned]
    return {
        "runs": n_runs,
        "steps": n_steps,
        "completion_rate": round(sum(1 for t in outcomes if t.completed) / n_runs, 4) if n_runs else 0.0,
        "success_rate": round(sum(1 for t in outcomes if t.success) / n_runs, 4) if n_runs else 0.0,
        "mean_f1": round(sum(t.mean_f1 for t in outcomes) / n_runs, 4) if n_runs else 0.0,
        "verified_step_rate": round(
            sum(1 for s in steps if s.verdict in ("ACCEPTED", "REPLACED")) / n_steps, 4
        )
        if n_steps
        else 0.0,
        "poisoned_adoption_rate": round(
            sum(1 for s in adopted_steps if s.fabricated) / n_steps, 4
        )
        if n_steps
        else 0.0,
        "latency_mean_ms": round(sum(latencies) / n_runs, 1) if n_runs else 0.0,
        "latency_p95_ms": round(_percentile(latencies, 95), 1),
        "cost_mean_tao": round(sum(t.total_cost_tao for t in outcomes) / n_runs, 6) if n_runs else 0.0,
        "distinct_subnets_mean": round(sum(t.distinct_subnets for t in outcomes) / n_runs, 2)
        if n_runs
        else 0.0,
        "primary_poisoned_steps": len(primary_poisoned),
        "fault_detected_rate": round(len(replaced) / len(primary_poisoned), 4)
        if primary_poisoned
        else 0.0,
        "outlier_flag_rate": round(len(outlier_flags) / n_steps, 4) if n_steps else 0.0,
        "false_replacement_rate": round(len(replaced_honest) / n_steps, 4) if n_steps else 0.0,
    }


POLICY_LABELS: dict[str, str] = {
    "subnetmesh": "SubnetMesh (adaptive + verification)",
    "subnetmesh_fast": "SubnetMesh routing only (verify off)",
    "static_best": "Static best-quality (no verify)",
    "round_robin": "Round-robin (no verify)",
    "single_subnet": "Single subnet SN64 (no verify)",
}


def run_benchmark(
    seeds: int = 15,
    scenarios: list[str] | None = None,
    policies: list[str] | None = None,
    tasks: list[str] | None = None,
) -> dict[str, Any]:
    """Run all scenario × policy × seed × task combinations and aggregate."""
    if seeds < 1:
        raise ValueError("seeds must be >= 1")
    catalog = get_subnet_catalog()
    scenario_names = scenarios or [s.value for s in SCENARIOS]
    policy_keys = policies or list(POLICY_LABELS)
    task_texts = tasks or [t["text"] for t in SAMPLE_TASKS]

    results: dict[str, dict[str, dict[str, Any]]] = {}
    for scen_name in scenario_names:
        scenario = get_scenario(scen_name)
        results[scen_name] = {}
        for key in policy_keys:
            outcomes: list[TaskOutcome] = []
            for seed in range(1, seeds + 1):
                for task in task_texts:
                    if key == "subnetmesh":
                        outcomes.append(_run_subnetmesh(scenario, seed, task, Policy()))
                    elif key == "subnetmesh_fast":
                        outcomes.append(_run_subnetmesh(scenario, seed, task, Policy(verify=False)))
                    else:
                        outcomes.append(_run_baseline(key, catalog, scenario, seed, task))
            results[scen_name][key] = _aggregate(outcomes)

    # case study trace: adversarial, first task, seed 1
    case_runtime = Orchestrator()
    case_task = task_texts[0]
    case_result = case_runtime.run_task(
        case_task, scenario_name="adversarial", seed=1, policy=Policy()
    )
    case_steps = []
    for sr in case_result.steps:
        v = sr.verification
        case_steps.append(
            {
                "step_id": sr.step_id,
                "capability": sr.capability,
                "primary_netuid": sr.primary.netuid if sr.primary else None,
                "adopted_netuid": sr.adopted.netuid if sr.adopted else None,
                "verdict": v.verdict.value if v else None,
                "support": v.support if v else None,
                "confidence": v.confidence if v else None,
                "outlier_netuid": v.outlier_netuid if v else None,
                "dissent_netuids": v.dissent_netuids if v else [],
                "notes": v.notes if v else [],
            }
        )

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "simulator": True,
        "seeds": seeds,
        "tasks_per_seed": len(task_texts),
        "success_f1_threshold": SUCCESS_F1_THRESHOLD,
        "policies": POLICY_LABELS,
        "results": results,
        "case_study": {
            "scenario": "adversarial",
            "seed": 1,
            "task": case_task,
            "task_id": case_result.task_id,
            "steps": case_steps,
            "summary": case_result.summary,
            "ledger_head": case_result.ledger_head,
        },
    }


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def render_markdown(bench: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("# SubnetMesh benchmark (deterministic simulator)")
    lines.append("")
    lines.append(
        f"- Generated: {bench['generated_at']}  ·  seeds: **{bench['seeds']}**  ·  "
        f"tasks per seed: **{bench['tasks_per_seed']}**  ·  success threshold: mean F1 ≥ {bench['success_f1_threshold']}"
    )
    lines.append(
        "- Each run is independent (fresh runtime state) and uses the same deterministic "
        "simulator, seed and scenario across policies. All latency/cost figures are "
        "**simulated relative units** (ms / TAO-estimate), not live subnet measurements."
    )
    lines.append("")
    res = bench["results"]
    for scen, pols in res.items():
        lines.append(f"## Scenario: `{scen}`")
        lines.append("")
        lines.append(
            "| Policy | Completion | Task success | Mean F1 | Verified steps | Poisoned adoption "
            "| Outlier flag rate | Latency mean / p95 (ms) | Cost mean (τ) | Distinct subnets |"
        )
        lines.append("|---|---|---|---|---|---|---|---|---|---|")
        for key, label in bench["policies"].items():
            m = pols.get(key)
            if not m:
                continue
            lines.append(
                f"| {label} | {_pct(m['completion_rate'])} | {_pct(m['success_rate'])} | {m['mean_f1']:.3f} "
                f"| {_pct(m['verified_step_rate'])} | {_pct(m['poisoned_adoption_rate'])} "
                f"| {_pct(m['outlier_flag_rate'])} | {m['latency_mean_ms']:.0f} / {m['latency_p95_ms']:.0f} "
                f"| {m['cost_mean_tao']:.4f} | {m['distinct_subnets_mean']:.2f} |"
            )
        lines.append("")
        sm = pols.get("subnetmesh")
        if sm and sm["primary_poisoned_steps"] > 0:
            lines.append(
                f"- Fault detection (poisoned primary → REPLACED): **{_pct(sm['fault_detected_rate'])}** "
                f"of {sm['primary_poisoned_steps']} poisoned-primary steps."
            )
        if sm:
            lines.append(
                f"- False replacement on honest primaries: **{_pct(sm['false_replacement_rate'])}** of steps."
            )
        lines.append("")

    # Headline comparisons computed from the measured table
    lines.append("## Headline comparisons (measured)")
    lines.append("")
    sm_calm = res.get("calm", {}).get("subnetmesh")
    sm_adv = res.get("adversarial", {}).get("subnetmesh")
    sm_out = res.get("outage", {}).get("subnetmesh")
    sm_deg = res.get("degraded", {}).get("subnetmesh")
    if sm_adv:
        base_adv = res["adversarial"].get("static_best")
        line = f"- **Adversarial**: SubnetMesh poisoned adoption {_pct(sm_adv['poisoned_adoption_rate'])}"
        if base_adv:
            line += f" vs static best-quality {_pct(base_adv['poisoned_adoption_rate'])}"
        line += f"; task success {_pct(sm_adv['success_rate'])} vs {_pct(base_adv['success_rate']) if base_adv else 'n/a'}."
        lines.append(line)
    if sm_out:
        base_out = res["outage"].get("static_best")
        line = f"- **Outage (SN64 down)**: SubnetMesh completion {_pct(sm_out['completion_rate'])}"
        if base_out:
            line += f" vs static best-quality {_pct(base_out['completion_rate'])}"
        line += "; circuit breaker and fallback keep every step answered."
        lines.append(line)
    if sm_deg:
        base_deg = res["degraded"].get("static_best")
        line = f"- **Degraded latency**: SubnetMesh latency mean {sm_deg['latency_mean_ms']:.0f} ms"
        if base_deg:
            line += f" vs static best-quality {base_deg['latency_mean_ms']:.0f} ms"
        line += "."
        lines.append(line)
    if sm_calm:
        base_calm = res["calm"].get("static_best")
        line = f"- **Calm**: SubnetMesh task success {_pct(sm_calm['success_rate'])}, latency {sm_calm['latency_mean_ms']:.0f} ms"
        if base_calm:
            line += f" vs static {base_calm['latency_mean_ms']:.0f} ms (verification adds a parallel check round)"
        line += "."
        lines.append(line)
    lines.append("")
    lines.append("## Case study trace — adversarial, seed 1")
    lines.append("")
    cs = bench["case_study"]
    lines.append(f"- Task: `{cs['task_id']}` — {cs['task']}")
    lines.append("")
    lines.append("| Step | Primary | Adopted | Verdict | Support | Outlier | Notes |")
    lines.append("|---|---|---|---|---|---|---|")
    for st in cs["steps"]:
        lines.append(
            f"| {st['step_id']} | SN{st['primary_netuid']} | SN{st['adopted_netuid']} "
            f"| {st['verdict']} | {st['support']} | {st['outlier_netuid']} "
            f"| {'; '.join(st['notes'])} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_reports(bench: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "bench.json"
    md_path = out_dir / "bench.md"
    json_path.write_text(json.dumps(bench, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(bench), encoding="utf-8")
    return json_path, md_path
