from __future__ import annotations

from subnetmesh.models import Capability, Policy, Verdict, jsonable
from subnetmesh.planner import make_plan


def test_base_plan_is_reason_verify_generate() -> None:
    plan = make_plan("Explain how fallback works")
    assert [s.capability for s in plan] == [Capability.REASON, Capability.VERIFY, Capability.GENERATE]
    assert [s.step_id for s in plan] == ["s1-reason", "s2-verify", "s3-generate"]
    assert [s.index for s in plan] == [0, 1, 2]


def test_search_keywords_add_search_step_english() -> None:
    plan = make_plan("Research the latest subnet costs")
    assert plan[0].capability == Capability.SEARCH
    assert plan[0].step_id == "s1-search"
    assert len(plan) == 4


def test_search_keywords_add_search_step_korean() -> None:
    plan = make_plan("SN1·SN4·SN64 추론 비용을 비교하고 추천해줘")
    assert plan[0].capability == Capability.SEARCH


def test_score_keywords_add_score_step() -> None:
    plan = make_plan("Score the risk and forecast the 2027 impact")
    caps = [s.capability for s in plan]
    assert caps[0] == Capability.SCORE
    assert caps[-3:] == [Capability.REASON, Capability.VERIFY, Capability.GENERATE]


def test_search_and_score_steps_order() -> None:
    plan = make_plan("research and forecast the latest numbers")
    assert [s.capability for s in plan][:2] == [Capability.SEARCH, Capability.SCORE]
    assert len(plan) == 5


def test_plan_always_ends_with_generate() -> None:
    for text in ["", "hello", "Find latest", "위험 점수 예측", "x" * 50]:
        plan = make_plan(text)
        assert plan[-1].capability == Capability.GENERATE
        assert len({s.step_id for s in plan}) == len(plan)


def test_policy_normalized_weights_sum_to_one() -> None:
    w = Policy().normalized_weights()
    assert abs(sum(w.values()) - 1.0) < 1e-9
    assert set(w) == {"quality", "reliability", "latency", "cost"}
    assert w["quality"] > w["latency"] == w["cost"]


def test_policy_degenerate_weights_fall_back_to_balanced() -> None:
    p = Policy(quality=0, reliability=0, latency=0, cost=0)
    w = p.normalized_weights()
    assert abs(sum(w.values()) - 1.0) < 1e-9
    assert abs(w["quality"] - 0.50 / 1.15) < 1e-9
    assert abs(w["reliability"] - 0.15 / 1.15) < 1e-9


def test_policy_negative_weights_are_clamped() -> None:
    p = Policy(quality=1.0, reliability=-5.0, latency=-1.0, cost=1.0)
    w = p.normalized_weights()
    assert w["reliability"] == 0.0
    assert w["latency"] == 0.0
    assert abs(w["quality"] - 0.5) < 1e-9


def test_policy_to_dict_contains_weights_and_flags() -> None:
    d = Policy(verify=False, max_attempts=2).to_dict()
    assert d["verify"] is False
    assert d["max_attempts"] == 2
    assert "weights" in d


def test_jsonable_converts_enums_and_dataclasses() -> None:
    policy = Policy()
    data = jsonable({"policy": policy, "verdict": Verdict.REPLACED, "caps": (Capability.SEARCH,)})
    assert data["verdict"] == "REPLACED"
    assert data["caps"] == ["search"]
    assert data["policy"]["quality"] == 0.5
