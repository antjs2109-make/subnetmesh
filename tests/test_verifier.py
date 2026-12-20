from __future__ import annotations

import pytest
from conftest import gt, make_response

from subnetmesh.models import AttemptStatus, Capability, Verdict
from subnetmesh.verifier import jaccard, verify


def test_jaccard_basics() -> None:
    assert jaccard(["a", "b"], ["a", "b"]) == 1.0
    assert jaccard(["a"], ["b"]) == 0.0
    assert jaccard([], ["a"]) == 0.0
    assert jaccard(["a", "b"], ["b", "c"]) == pytest.approx(1 / 3)
    assert jaccard(["a", "a", "b"], ["a", "b"]) == 1.0


def test_two_agreeing_sources_accepted() -> None:
    primary = make_response(64, gt()[:10], role="primary")
    v = make_response(53, gt()[1:11])
    res = verify(primary, [v])
    assert res.verdict == Verdict.ACCEPTED
    assert res.support == 2 and res.total_checked == 2
    assert res.adopted.netuid == 64
    assert res.outlier_netuid is None
    assert res.checks[0].agrees_with_adopted is True
    assert res.confidence > 0.5
    assert res.primary_similarity_to_adopted == 1.0


def test_one_agrees_one_disagrees_accepted_with_dissent() -> None:
    primary = make_response(64, gt(), role="primary")
    good = make_response(53, gt()[:11])
    bad = make_response(4, ["FAB-1:aa", "FAB-2:bb"])
    res = verify(primary, [good, bad])
    assert res.verdict == Verdict.ACCEPTED
    assert res.support == 2 and res.total_checked == 3
    assert res.dissent_netuids == [4]
    agree_flags = {c.netuid: c.agrees_with_adopted for c in res.checks}
    assert agree_flags == {53: True, 4: False}


def test_poisoned_primary_is_replaced_by_independent_consensus() -> None:
    primary = make_response(64, ["FAB-1:aa", "FAB-2:bb"], role="primary", quality=0.1)
    v1 = make_response(53, gt()[:10], quality=0.91)
    v2 = make_response(1, gt()[2:12], quality=0.85)
    res = verify(primary, [v1, v2])
    assert res.verdict == Verdict.REPLACED
    assert res.outlier_netuid == 64
    assert res.support == 2 and res.total_checked == 3
    assert res.adopted.netuid == 53  # higher quality member of the consensus
    assert res.adopted.claims == gt()[:10]
    assert res.dissent_netuids == []
    assert res.primary_similarity_to_adopted < 0.2
    assert res.confidence > 0.6
    assert any("outvoted" in n for n in res.notes)


def test_primary_compatible_with_larger_consensus_clique_is_accepted() -> None:
    # regression: 4 nodes where {primary,53} agree and {53,18,13} form a size-3 clique
    claims_44 = ["A", "B", "C", "D", "E", "F", "G"]
    claims_53 = ["A", "B", "C", "D", "E", "H"]  # sim 5/8=0.625 with primary
    claims_18 = ["A", "B", "C", "H", "I", "J"]  # sim with 53: 4/8=0.5; with primary 3/10=0.3
    claims_13 = ["A", "B", "C", "H", "K", "L"]  # sim with 53: 4/8, with 18: 4/8, with primary 3/10
    primary = make_response(44, claims_44, role="primary", quality=0.85)
    v53 = make_response(53, claims_53, quality=0.91)
    v18 = make_response(18, claims_18, quality=0.69)
    v13 = make_response(13, claims_13, quality=0.6, role="tiebreak")
    res = verify(primary, [v53, v18, v13])
    assert res.verdict == Verdict.ACCEPTED
    assert res.outlier_netuid is None
    assert res.adopted.netuid == 53
    assert res.support == 4 and res.total_checked == 4
    assert all(c.agrees_with_adopted for c in res.checks)


def test_single_disagreeing_verifier_is_inconclusive() -> None:
    primary = make_response(64, gt(), role="primary")
    v = make_response(53, ["X1", "X2", "X3"])
    res = verify(primary, [v])
    assert res.verdict == Verdict.INCONCLUSIVE
    assert res.support == 1
    assert res.confidence == 0.3
    assert res.adopted.netuid == 64
    assert res.outlier_netuid is None


def test_no_verifier_answered_is_unverified() -> None:
    primary = make_response(64, gt(), role="primary")
    failed = make_response(53, [], status=AttemptStatus.ERROR, error="boom")
    res = verify(primary, [failed])
    assert res.verdict == Verdict.UNVERIFIED
    assert res.support == 1
    assert res.adopted.netuid == 64
    assert res.checks[0].status == AttemptStatus.ERROR
    assert res.checks[0].agrees_with_adopted is False
    assert any("no verifier" in n for n in res.notes)


def test_failed_verifier_is_reported_but_does_not_vote() -> None:
    primary = make_response(64, gt(), role="primary")
    good = make_response(53, gt()[:11])
    failed = make_response(4, [], status=AttemptStatus.TIMEOUT, error="timeout")
    res = verify(primary, [good, failed])
    assert res.verdict == Verdict.ACCEPTED
    assert res.total_checked == 2
    assert res.support == 2
    assert len(res.checks) == 2
    assert {c.netuid: c.status for c in res.checks}[4] == AttemptStatus.TIMEOUT


def test_same_netuid_verifier_cannot_vote() -> None:
    primary = make_response(64, ["FAB-1:aa"], role="primary")
    same_subnet = make_response(64, gt(), uid=17)  # same netuid, different miner
    other = make_response(53, ["Z1", "Z2"])
    res = verify(primary, [same_subnet, other])
    # same-netuid response is excluded from voting -> no agreeing pair remains
    assert res.verdict == Verdict.INCONCLUSIVE
    assert res.total_checked == 2


def test_competing_disjoint_equal_cliques_are_inconclusive() -> None:
    primary = make_response(1, ["A", "B", "C", "D"], role="primary")
    v1 = make_response(2, ["A", "B", "C", "E"])
    v2 = make_response(3, ["W", "X", "Y", "Z"])
    v3 = make_response(4, ["W", "X", "Y", "Q"])
    res = verify(primary, [v1, v2, v3])
    # {primary, v1} and {v2, v3} are disjoint equal-size cliques
    assert res.verdict == Verdict.INCONCLUSIVE
    assert any("equal size" in n for n in res.notes)


def test_confidence_bounds_and_threshold_override() -> None:
    primary = make_response(64, gt(), role="primary", capability=Capability.GENERATE)
    v = make_response(53, gt()[:10])
    loose = verify(primary, [v], threshold=0.0)
    strict = verify(primary, [v], threshold=0.99)
    assert loose.verdict == Verdict.ACCEPTED
    assert strict.verdict == Verdict.INCONCLUSIVE
    assert 0.0 <= loose.confidence <= 1.0
    assert 0.0 <= strict.confidence <= 1.0
