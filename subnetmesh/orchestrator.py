"""Orchestrator: plan → route → invoke → verify → append provenance ledger."""

from __future__ import annotations

import hashlib
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from subnetmesh.adapters import AdapterRequest, SimulatedAdapter, SubnetAdapter
from subnetmesh.catalog import BASE_TIMESTAMP_ISO, DISSENT_FABRICATION_FLOOR, get_scenario, get_subnet_catalog
from subnetmesh.ledger import ProvenanceLedger
from subnetmesh.models import (
    AttemptStatus,
    Candidate,
    Capability,
    Policy,
    StepResult,
    StepSpec,
    SubnetResponse,
    SubnetSpec,
    TaskResult,
    Verdict,
    VerificationResult,
)
from subnetmesh.planner import make_plan
from subnetmesh.router import Router, RuntimeState
from subnetmesh.simulator import make_task_id
from subnetmesh.verifier import verify

VERIFIER_MIN_QUALITY = 0.65
TIEBREAK_MIN_QUALITY = 0.50
MAX_TIEBREAKERS = 2
DEFAULT_VERIFIERS = 2
MAX_CANDIDATES_IN_LEDGER = 8


class Orchestrator:
    """Long-lived agent runtime: keeps network state + ledger across tasks."""

    def __init__(
        self,
        catalog: tuple[SubnetSpec, ...] | None = None,
        ledger_path: Path | None = None,
    ) -> None:
        self.catalog: tuple[SubnetSpec, ...] = (
            tuple(catalog) if catalog is not None else get_subnet_catalog()
        )
        self.ledger = ProvenanceLedger(ledger_path)
        self.state = RuntimeState(self.catalog)
        self.logical_clock_ms = 0.0
        self.runs = 0

    def reset(self) -> None:
        self.state.reset()
        self.ledger.clear()
        self.logical_clock_ms = 0.0
        self.runs = 0

    # -- helpers -----------------------------------------------------------
    def _timestamp(self, delta_ms: float) -> str:
        self.logical_clock_ms += delta_ms
        base = datetime.fromisoformat(BASE_TIMESTAMP_ISO)
        return (base + timedelta(milliseconds=self.logical_clock_ms)).isoformat()

    def _record_call(self, resp: SubnetResponse) -> None:
        if resp.ok:
            self.state.record_success(resp.netuid, resp.uid, resp.latency_ms)
        else:
            self.state.record_failure(resp.netuid, resp.uid, resp.latency_ms, resp.status.value)

    def _pick_verifiers(
        self,
        ranked: list[Candidate],
        capability: Capability,
        queried: set[int],
        n: int,
        min_quality: float = VERIFIER_MIN_QUALITY,
    ) -> list[Candidate]:
        specs = {s.netuid: s for s in self.catalog}
        picks: list[Candidate] = []
        seen: set[int] = set(queried)
        for cand in ranked:
            if cand.excluded is not None or cand.netuid in seen:
                continue
            spec = specs[cand.netuid]
            if spec.capabilities.get(capability, 0.0) < min_quality:
                continue
            picks.append(cand)
            seen.add(cand.netuid)
            if len(picks) >= n:
                break
        return picks

    def _update_trust(self, v: VerificationResult) -> None:
        if v.verdict == Verdict.REPLACED and v.outlier_netuid is not None:
            if v.primary_similarity_to_adopted < DISSENT_FABRICATION_FLOOR:
                before, after, quarantined = self.state.record_outlier(v.outlier_netuid)
                note = f"SN{v.outlier_netuid} flagged as outlier — trust {before:.2f}→{after:.2f}"
                if quarantined:
                    note += " (quarantined)"
                v.notes.append(note)
            else:
                v.notes.append(
                    f"SN{v.outlier_netuid} replaced after noisy disagreement "
                    f"(similarity {v.primary_similarity_to_adopted:.2f}) — no outlier penalty"
                )
        elif v.verdict == Verdict.ACCEPTED:
            self.state.record_agreement(v.adopted.netuid)
            for check in v.checks:
                if (
                    check.status == AttemptStatus.OK
                    and check.agrees_with_adopted
                    and check.netuid != v.adopted.netuid
                ):
                    self.state.record_agreement(check.netuid, as_verifier=True)
        for netuid in v.dissent_netuids:
            dissent_check = next((c for c in v.checks if c.netuid == netuid), None)
            if dissent_check is not None and dissent_check.similarity_to_adopted >= DISSENT_FABRICATION_FLOOR:
                v.notes.append(
                    f"SN{netuid} dissented within noise (similarity {dissent_check.similarity_to_adopted:.2f}) — no penalty"
                )
                continue
            before, after, quarantined = self.state.record_dissent(netuid)
            note = f"SN{netuid} dissent flagged — trust {before:.2f}→{after:.2f}"
            if quarantined:
                note += " (quarantined)"
            v.notes.append(note)

    # -- step execution ----------------------------------------------------
    def _run_step(
        self,
        adapter: SubnetAdapter,
        router: Router,
        policy: Policy,
        scenario_name: str,
        seed: int,
        task_id: str,
        step: StepSpec,
    ) -> StepResult:
        cap = step.capability
        ranked = router.rank(cap, policy)

        # 1) Primary attempts with fallback ---------------------------------
        attempts: list[SubnetResponse] = []
        primary: SubnetResponse | None = None
        failed_netuids: set[int] = set()
        for cand in ranked:
            if cand.excluded is not None or cand.netuid in failed_netuids:
                continue
            if len(attempts) >= policy.max_attempts:
                break
            req = AdapterRequest(
                task_id=task_id,
                step_id=step.step_id,
                objective=step.objective,
                netuid=cand.netuid,
                uid=cand.uid,
                capability=cap,
                timeout_ms=policy.timeout_ms,
                role="primary",
            )
            resp = adapter.invoke(req)
            attempts.append(resp)
            self._record_call(resp)
            if resp.ok:
                primary = resp
                break
            failed_netuids.add(cand.netuid)

        if primary is None:
            step_latency = sum(a.latency_ms for a in attempts)
            timestamp = self._timestamp(step_latency)
            payload: dict[str, Any] = {
                "objective": step.objective,
                "scenario": scenario_name,
                "seed": seed,
                "policy": policy.to_dict(),
                "candidates": [c.to_dict() for c in ranked[:MAX_CANDIDATES_IN_LEDGER]],
                "attempts": [a.to_dict() for a in attempts],
                "verifier_calls": [],
                "verification": None,
                "output": None,
                "error": "all candidate attempts failed",
            }
            rec = self.ledger.append(
                timestamp=timestamp,
                task_id=task_id,
                step_id=step.step_id,
                capability=cap.value,
                chosen_netuid=-1,
                chosen_uid=-1,
                verdict="FAILED",
                payload=payload,
            )
            return StepResult(
                step_id=step.step_id,
                index=step.index,
                capability=cap.value,
                title=step.title,
                objective=step.objective,
                candidates=ranked[:MAX_CANDIDATES_IN_LEDGER],
                primary=None,
                attempts=attempts,
                verification=None,
                adopted=None,
                ledger_seq=rec.seq,
                ledger_hash=rec.hash,
                step_latency_ms=round(step_latency, 1),
                step_cost_tao=round(sum(a.cost_tao for a in attempts), 6),
                error="all candidate attempts failed",
            )

        # 2) Cross-subnet verification --------------------------------------
        verification: VerificationResult | None = None
        verifier_calls: list[SubnetResponse] = []
        verification_latency = 0.0
        if policy.verify:
            queried: set[int] = {primary.netuid}
            v_resps: list[SubnetResponse] = []

            def _invoke_verifier(cand: Candidate, role: str) -> SubnetResponse:
                req = AdapterRequest(
                    task_id=task_id,
                    step_id=step.step_id,
                    objective=step.objective,
                    netuid=cand.netuid,
                    uid=cand.uid,
                    capability=cap,
                    timeout_ms=policy.timeout_ms,
                    role=role,
                )
                resp = adapter.invoke(req)
                verifier_calls.append(resp)
                queried.add(cand.netuid)
                self._record_call(resp)
                v_resps.append(resp)
                return resp

            # initial round: keep trying distinct subnets until 2 verifiers answer OK
            while sum(1 for r in v_resps if r.ok) < DEFAULT_VERIFIERS:
                cands = self._pick_verifiers(ranked, cap, queried, 1, min_quality=VERIFIER_MIN_QUALITY)
                if not cands:
                    break
                _invoke_verifier(cands[0], "verifier")
            verification_latency = max((r.latency_ms for r in v_resps), default=0.0)
            verification = verify(primary, v_resps, policy.agreement_threshold)

            if verification.verdict == Verdict.INCONCLUSIVE:
                ok_tiebreaks = 0
                while ok_tiebreaks < MAX_TIEBREAKERS:
                    cands = self._pick_verifiers(
                        ranked, cap, queried, 1, min_quality=TIEBREAK_MIN_QUALITY
                    )
                    if not cands:
                        break
                    tb_resp = _invoke_verifier(cands[0], "tiebreak")
                    verification_latency += tb_resp.latency_ms
                    if tb_resp.ok:
                        ok_tiebreaks += 1
                    verification = verify(primary, v_resps, policy.agreement_threshold)
                    if verification.verdict != Verdict.INCONCLUSIVE:
                        break
                if verification.verdict == Verdict.INCONCLUSIVE:
                    verification.notes.append("escalation did not produce a majority")
            self._update_trust(verification)

        adopted = verification.adopted if verification is not None else primary
        step_latency = sum(a.latency_ms for a in attempts) + verification_latency
        step_cost = sum(a.cost_tao for a in attempts) + sum(v.cost_tao for v in verifier_calls)

        # 3) Provenance ledger ----------------------------------------------
        timestamp = self._timestamp(step_latency)
        payload = {
            "objective": step.objective,
            "scenario": scenario_name,
            "seed": seed,
            "policy": policy.to_dict(),
            "candidates": [c.to_dict() for c in ranked[:MAX_CANDIDATES_IN_LEDGER]],
            "attempts": [a.to_dict() for a in attempts],
            "verifier_calls": [v.to_dict() for v in verifier_calls],
            "verification": verification.to_dict() if verification is not None else None,
            "output": adopted.to_dict(),
            "output_claims_hash": hashlib.sha256("|".join(sorted(adopted.claims)).encode("utf-8")).hexdigest()[:16],
        }
        rec = self.ledger.append(
            timestamp=timestamp,
            task_id=task_id,
            step_id=step.step_id,
            capability=cap.value,
            chosen_netuid=adopted.netuid,
            chosen_uid=adopted.uid,
            verdict=verification.verdict.value if verification is not None else Verdict.UNVERIFIED.value,
            payload=payload,
        )
        return StepResult(
            step_id=step.step_id,
            index=step.index,
            capability=cap.value,
            title=step.title,
            objective=step.objective,
            candidates=ranked[:MAX_CANDIDATES_IN_LEDGER],
            primary=primary,
            attempts=attempts,
            verification=verification,
            adopted=adopted,
            ledger_seq=rec.seq,
            ledger_hash=rec.hash,
            step_latency_ms=round(step_latency, 1),
            step_cost_tao=round(step_cost, 6),
        )

    # -- task execution ----------------------------------------------------
    def run_task(
        self,
        task: str,
        *,
        scenario_name: str = "calm",
        seed: int = 7,
        policy: Policy | None = None,
    ) -> TaskResult:
        task = task.strip()
        if not task:
            raise ValueError("task must not be empty")
        policy = policy or Policy()
        scenario = get_scenario(scenario_name)
        adapter: SubnetAdapter = SimulatedAdapter(self.catalog, scenario, seed)
        self.runs += 1
        task_id = make_task_id(task, scenario.name.value, seed)
        plan = make_plan(task)
        router = Router(self.catalog, self.state)

        step_results: list[StepResult] = []
        for step in plan:
            step_results.append(
                self._run_step(adapter, router, policy, scenario.name.value, seed, task_id, step)
            )

        distinct: set[int] = set()
        verdicts: Counter[str] = Counter()
        confidences: list[float] = []
        outliers: set[int] = set()
        for sr in step_results:
            for a in sr.attempts:
                if a.ok:
                    distinct.add(a.netuid)
            if sr.verification is not None:
                verdicts[sr.verification.verdict.value] += 1
                confidences.append(sr.verification.confidence)
                if sr.verification.outlier_netuid is not None:
                    outliers.add(sr.verification.outlier_netuid)
                for c in sr.verification.checks:
                    if c.status == AttemptStatus.OK:
                        distinct.add(c.netuid)

        completed = sum(1 for s in step_results if s.adopted is not None)
        verified_steps = verdicts.get(Verdict.ACCEPTED.value, 0) + verdicts.get(Verdict.REPLACED.value, 0)
        summary: dict[str, Any] = {
            "total_latency_ms": round(sum(s.step_latency_ms for s in step_results), 1),
            "total_cost_tao": round(sum(s.step_cost_tao for s in step_results), 6),
            "steps": len(step_results),
            "completed_steps": completed,
            "failed_steps": len(step_results) - completed,
            "distinct_subnets": sorted(distinct),
            "distinct_subnet_count": len(distinct),
            "verdicts": dict(verdicts),
            "verified_steps": verified_steps,
            "mean_confidence": round(sum(confidences) / len(confidences), 4) if confidences else 0.0,
            "outliers_flagged": sorted(outliers),
            "quarantined": sorted(n for n, ss in self.state.subnets.items() if ss.quarantined),
        }
        plan_dicts = [
            {
                "step_id": s.step_id,
                "index": s.index,
                "capability": s.capability.value,
                "title": s.title,
                "objective": s.objective,
            }
            for s in plan
        ]
        return TaskResult(
            task_id=task_id,
            task=task,
            scenario=scenario.name.value,
            seed=seed,
            policy=policy.to_dict(),
            plan=plan_dicts,
            steps=step_results,
            summary=summary,
            ledger_head=self.ledger.head_hash(),
        )
