from __future__ import annotations

from pathlib import Path

import pytest

from subnetmesh.ledger import ProvenanceLedger
from subnetmesh.models import AttemptStatus, Policy, Verdict
from subnetmesh.orchestrator import Orchestrator

TASK = "Research the latest Bittensor inference subnet costs and summarize them in a one-page procurement brief."


def test_calm_run_all_verified() -> None:
    o = Orchestrator()
    r = o.run_task(TASK, scenario_name="calm", seed=1)
    assert r.task_id.startswith("task-")
    assert len(r.steps) == 4
    assert [s.capability for s in r.steps] == ["search", "reason", "verify", "generate"]
    assert r.summary["completed_steps"] == 4
    assert r.summary["failed_steps"] == 0
    assert r.summary["verdicts"] == {"ACCEPTED": 4}
    assert r.summary["verified_steps"] == 4
    assert r.summary["distinct_subnet_count"] >= 4
    assert r.summary["outliers_flagged"] == []
    assert r.summary["quarantined"] == []
    assert r.summary["mean_confidence"] > 0.5
    for step in r.steps:
        assert step.adopted is not None
        assert step.verification is not None
        assert step.verification.verdict == Verdict.ACCEPTED
        assert step.ledger_seq >= 1
        assert len(step.ledger_hash) == 64
    verification = o.ledger.verify()
    assert verification.valid is True
    assert verification.records == len(r.steps)
    assert r.ledger_head == o.ledger.head_hash()


def test_run_is_deterministic_across_fresh_runtimes() -> None:
    a = Orchestrator().run_task(TASK, scenario_name="calm", seed=3)
    b = Orchestrator().run_task(TASK, scenario_name="calm", seed=3)
    assert a.to_dict() == b.to_dict()


def test_different_seed_changes_result() -> None:
    a = Orchestrator().run_task(TASK, scenario_name="calm", seed=3)
    b = Orchestrator().run_task(TASK, scenario_name="calm", seed=4)
    assert a.task_id != b.task_id
    assert a.ledger_head != b.ledger_head


def test_adversarial_run_detects_and_replaces_poisoned_primary() -> None:
    o = Orchestrator()
    r = o.run_task(TASK, scenario_name="adversarial", seed=1)
    assert r.summary["verdicts"].get("REPLACED", 0) >= 1
    assert 64 in r.summary["outliers_flagged"]
    reason = next(s for s in r.steps if s.capability == "reason")
    assert reason.primary is not None and reason.primary.netuid == 64
    assert any(c.startswith("FAB-") for c in reason.primary.claims)
    assert reason.adopted is not None and reason.adopted.netuid != 64
    assert reason.adopted is not None and not any(c.startswith("FAB-") for c in reason.adopted.claims)
    assert reason.verification is not None
    assert reason.verification.verdict == Verdict.REPLACED
    assert reason.verification.outlier_netuid == 64
    assert reason.verification.support == 2
    # no poisoned claim is ever adopted
    for step in r.steps:
        assert step.adopted is not None
        assert not any(c.startswith("FAB-") for c in step.adopted.claims)
    # outlier trust is demoted in runtime state
    assert o.state.subnets[64].trust < 1.0
    assert o.state.subnets[64].outliers_flagged == 1
    assert o.ledger.verify().valid is True
    replaced_record = o.ledger.records[reason.ledger_seq - 1]
    assert replaced_record.verdict == "REPLACED"
    assert replaced_record.payload["verification"]["outlier_netuid"] == 64


def test_demoted_subnet_is_avoided_and_quarantined_on_later_runs() -> None:
    o = Orchestrator()
    o.run_task(TASK, scenario_name="adversarial", seed=1)
    second = o.run_task(TASK, scenario_name="adversarial", seed=1)
    assert o.state.subnets[64].quarantined is True
    assert o.state.subnets[4].quarantined is True
    assert 64 in second.summary["quarantined"]
    for step in second.steps:
        assert step.primary is not None and step.primary.netuid != 64
        assert step.adopted is not None and step.adopted.netuid != 64
        for cand in step.candidates:
            if cand.netuid in (4, 64):
                assert cand.excluded == "quarantined"


def test_outage_falls_back_and_opens_breaker() -> None:
    o = Orchestrator()
    r = o.run_task(TASK, scenario_name="outage", seed=1)
    assert r.summary["completed_steps"] == 4
    assert r.summary["failed_steps"] == 0
    reason = next(s for s in r.steps if s.capability == "reason")
    assert any(a.netuid == 64 and a.status == AttemptStatus.ERROR for a in reason.attempts)
    assert reason.primary is not None and reason.primary.netuid != 64
    assert o.state.subnets[64].outliers_flagged == 0  # a failure is not an outlier
    assert o.state.breaker_state(64) in ("open", "half_open")
    for step in r.steps:
        assert step.adopted is not None and step.adopted.netuid != 64
    assert o.ledger.verify().valid is True


def test_degraded_latency_triggers_slowdown_and_still_completes() -> None:
    calm = Orchestrator().run_task(TASK, scenario_name="calm", seed=1)
    degraded = Orchestrator().run_task(TASK, scenario_name="degraded", seed=1)
    assert degraded.summary["completed_steps"] == 4
    assert degraded.summary["total_latency_ms"] > calm.summary["total_latency_ms"]
    assert all(s.adopted is not None for s in degraded.steps)


def test_verify_disabled_skips_verification() -> None:
    o = Orchestrator()
    r = o.run_task(TASK, scenario_name="calm", seed=1, policy=Policy(verify=False))
    assert all(s.verification is None for s in r.steps)
    assert r.summary["verified_steps"] == 0
    assert r.summary["verdicts"] == {}
    assert all(rec.verdict == "UNVERIFIED" for rec in o.ledger.records)
    assert r.summary["completed_steps"] == 4


def test_ledger_timestamps_are_monotonic() -> None:
    o = Orchestrator()
    o.run_task(TASK, scenario_name="calm", seed=1)
    stamps = [rec.timestamp for rec in o.ledger.records]
    assert stamps == sorted(stamps)
    assert len(set(stamps)) == len(stamps)


def test_ledger_persistence_with_path(tmp_path: Path) -> None:
    path = tmp_path / "prov.jsonl"
    o = Orchestrator(ledger_path=path)
    r = o.run_task(TASK, scenario_name="calm", seed=1)
    assert path.exists()
    reloaded = ProvenanceLedger(path)
    assert reloaded.verify().valid is True
    assert len(reloaded.records) == len(r.steps)
    assert reloaded.head_hash() == r.ledger_head
    # continuing in a new runtime appends to the same chain
    o2 = Orchestrator(ledger_path=path)
    r2 = o2.run_task("Explain fallback routing", scenario_name="calm", seed=2)
    assert len(reloaded.records) + len(r2.steps) == len(ProvenanceLedger(path).records)
    assert ProvenanceLedger(path).verify().valid is True


def test_reset_clears_runtime_and_ledger(tmp_path: Path) -> None:
    o = Orchestrator(ledger_path=tmp_path / "l.jsonl")
    o.run_task(TASK, scenario_name="adversarial", seed=1)
    o.reset()
    assert o.ledger.records == []
    assert o.runs == 0
    assert o.state.route_clock == 0
    assert o.state.subnets[64].trust == 1.0
    assert o.ledger.verify().valid is True


def test_empty_task_raises() -> None:
    with pytest.raises(ValueError):
        Orchestrator().run_task("   ")


def test_max_attempts_one_still_completes_outage() -> None:
    o = Orchestrator()
    r = o.run_task(TASK, scenario_name="outage", seed=1, policy=Policy(max_attempts=1))
    # if the first candidate of a step is the down subnet and only one attempt is allowed,
    # that step may fail — the loop must stay bounded and the ledger must stay valid
    assert len(r.steps) == 4
    assert o.ledger.verify().valid is True


def test_plan_payload_in_task_result() -> None:
    r = Orchestrator().run_task("Score the risk and forecast impact", scenario_name="calm", seed=2)
    caps = [p["capability"] for p in r.plan]
    assert caps[0] == "score"
    assert caps[-1] == "generate"
    assert len(r.plan) == len(r.steps)
