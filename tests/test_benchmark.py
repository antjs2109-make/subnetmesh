from __future__ import annotations

import json
from pathlib import Path

import pytest

from subnetmesh.benchmark import (
    POLICY_LABELS,
    _aggregate,
    _has_fabricated,
    render_markdown,
    run_benchmark,
    score_claims,
    write_reports,
)
from subnetmesh.catalog import SAMPLE_TASKS
from subnetmesh.models import Capability


def test_score_claims_perfect_and_empty() -> None:
    task_id = "task-x"
    gt_claims = [f"C{i}" for i in range(12)]
    from subnetmesh.simulator import ground_truth_claims

    gt = ground_truth_claims(1, task_id, "s1-reason", Capability.REASON)
    f1, precision, recall = score_claims(1, task_id, "s1-reason", Capability.REASON, gt)
    assert f1 == 1.0 and precision == 1.0 and recall == 1.0
    assert score_claims(1, task_id, "s1-reason", Capability.REASON, []) == (0.0, 0.0, 0.0)
    f1b, precision_b, recall_b = score_claims(1, task_id, "s1-reason", Capability.REASON, ["FAB-1:xx", "FAB-2:yy"])
    assert f1b == 0.0 and precision_b == 0.0 and recall_b == 0.0
    assert len(gt) == 12 and len(gt_claims) == 12


def test_has_fabricated() -> None:
    assert _has_fabricated(["FAB-1:aa", "C1"]) is True
    assert _has_fabricated(["C1", "C2"]) is False
    assert _has_fabricated([]) is False


def test_small_benchmark_structure_and_policies() -> None:
    bench = run_benchmark(seeds=1, tasks=[SAMPLE_TASKS[0]["text"]])
    assert bench["simulator"] is True
    assert bench["seeds"] == 1
    assert set(bench["results"]) == {"calm", "degraded", "outage", "adversarial"}
    for scen, pols in bench["results"].items():
        assert scen in ("calm", "degraded", "outage", "adversarial")
        assert set(pols) == set(POLICY_LABELS)
        for metrics in pols.values():
            assert metrics["runs"] == 1
            assert 0.0 <= metrics["completion_rate"] <= 1.0
            assert 0.0 <= metrics["success_rate"] <= 1.0
            assert metrics["latency_mean_ms"] >= 0
            assert metrics["distinct_subnets_mean"] >= 0
    # adversarial: adaptive verification must beat the no-verification baselines
    adv = bench["results"]["adversarial"]
    assert adv["subnetmesh"]["poisoned_adoption_rate"] == 0.0
    assert adv["subnetmesh_fast"]["poisoned_adoption_rate"] > 0.0
    assert adv["subnetmesh"]["success_rate"] > adv["static_best"]["success_rate"]
    # outage: single subnet cannot complete
    assert bench["results"]["outage"]["single_subnet"]["completion_rate"] == 0.0
    assert bench["results"]["outage"]["subnetmesh"]["completion_rate"] == 1.0
    # case study present
    cs = bench["case_study"]
    assert cs["scenario"] == "adversarial"
    assert len(cs["steps"]) == 4


def test_benchmark_is_deterministic() -> None:
    a = run_benchmark(seeds=1, tasks=[SAMPLE_TASKS[0]["text"]])
    b = run_benchmark(seeds=1, tasks=[SAMPLE_TASKS[0]["text"]])
    a.pop("generated_at")
    b.pop("generated_at")
    assert a == b


def test_invalid_seed_count_raises() -> None:
    with pytest.raises(ValueError):
        run_benchmark(seeds=0)


def test_render_markdown_and_write_reports(tmp_path: Path) -> None:
    bench = run_benchmark(seeds=1, tasks=[SAMPLE_TASKS[0]["text"]], scenarios=["calm", "adversarial"])
    md = render_markdown(bench)
    assert "# SubnetMesh benchmark" in md
    assert "`calm`" in md
    assert "`adversarial`" in md
    assert "SubnetMesh (adaptive + verification)" in md
    assert "Case study trace" in md
    json_path, md_path = write_reports(bench, tmp_path)
    assert json_path.exists() and md_path.exists()
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["results"]["calm"]["subnetmesh"]["runs"] == 1
    assert md_path.read_text(encoding="utf-8") == md


def test_aggregate_empty_outcomes_is_safe() -> None:
    metrics = _aggregate([])
    assert metrics["runs"] == 0
    assert metrics["completion_rate"] == 0.0
    assert metrics["mean_f1"] == 0.0
