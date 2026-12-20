"""Cross-subnet verification: claim-set agreement, quorum and outlier detection.

Agreement is evaluated on maximal *cliques* of the pairwise claim-similarity graph
(not transitive connected components), so A≈B and B≈C never lets A and C support
each other without agreeing directly.  Two or more *distinct* subnets (netuid
diversity, not uid diversity) must agree for an answer to be accepted, which means a
single compromised subnet cannot outvote honest ones with its own miners.
"""

from __future__ import annotations

from collections.abc import Sequence

from subnetmesh.catalog import AGREEMENT_THRESHOLD
from subnetmesh.models import (
    AgreementCheck,
    SubnetResponse,
    Verdict,
    VerificationResult,
)


def jaccard(a: Sequence[str], b: Sequence[str]) -> float:
    """Jaccard similarity between two claim sets (0.0 when either is empty)."""
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def _similarity_matrix(nodes: Sequence[SubnetResponse]) -> list[list[float]]:
    n = len(nodes)
    sim = [[0.0] * n for _ in range(n)]
    for i in range(n):
        sim[i][i] = 1.0
        for j in range(i + 1, n):
            s = jaccard(nodes[i].claims, nodes[j].claims)
            sim[i][j] = s
            sim[j][i] = s
    return sim


def _maximal_cliques(n: int, sim: list[list[float]], threshold: float) -> list[list[int]]:
    """All maximal cliques of size ≥ 2 in the agreement graph (n is at most 4)."""
    candidates: list[list[int]] = []
    for mask in range(1, 1 << n):
        members = [i for i in range(n) if (mask >> i) & 1]
        if len(members) < 2:
            continue
        pairwise_ok = True
        for a_idx in range(len(members)):
            for b_idx in range(a_idx + 1, len(members)):
                if sim[members[a_idx]][members[b_idx]] < threshold:
                    pairwise_ok = False
                    break
            if not pairwise_ok:
                break
        if pairwise_ok:
            candidates.append(members)
    maximal = [
        c
        for c in candidates
        if not any(set(c) < set(d) for d in candidates)
    ]
    return maximal


def verify(
    primary: SubnetResponse,
    verifiers: Sequence[SubnetResponse],
    threshold: float = AGREEMENT_THRESHOLD,
) -> VerificationResult:
    """Decide whether the primary answer is supported by independent subnets.

    ``verifiers`` may include failed attempts (reported in ``checks`` but they do not
    vote).  Voting sources are expected to come from distinct netuids.
    """
    ok_vs = [v for v in verifiers if v.ok and v.netuid != primary.netuid]
    nodes: list[SubnetResponse] = [primary, *ok_vs]
    notes: list[str] = []
    total_sources = len(nodes)

    def _failed_checks() -> list[AgreementCheck]:
        out: list[AgreementCheck] = []
        for v in verifiers:
            if v.ok and v.netuid != primary.netuid:
                continue
            out.append(
                AgreementCheck(
                    netuid=v.netuid,
                    subnet_name=v.subnet_name,
                    uid=v.uid,
                    role=v.role,
                    status=v.status,
                    claims=list(v.claims),
                    text=v.text,
                    latency_ms=v.latency_ms,
                    cost_tao=v.cost_tao,
                    quality=v.quality,
                    similarity_to_primary=0.0,
                    similarity_to_adopted=0.0,
                    agrees_with_adopted=False,
                )
            )
        return out

    if not ok_vs:
        notes.append("no verifier responded — answer returned unverified")
        return VerificationResult(
            verdict=Verdict.UNVERIFIED,
            support=1,
            total_checked=1,
            confidence=0.30,
            threshold=threshold,
            checks=_failed_checks(),
            adopted=primary,
            outlier_netuid=None,
            dissent_netuids=[],
            notes=notes,
            primary_similarity_to_adopted=1.0,
        )

    sim = _similarity_matrix(nodes)
    cliques = _maximal_cliques(len(nodes), sim, threshold)

    def _clique_key(c: list[int]) -> tuple[int, int, float]:
        mean_pair = sum(sim[i][j] for i in c for j in c if i < j) / max(1, len(c) * (len(c) - 1) // 2)
        return (len(c), 1 if 0 in c else 0, mean_pair)

    ranked_cliques = sorted(cliques, key=_clique_key, reverse=True)
    best_clique = ranked_cliques[0] if ranked_cliques else [0]
    best_size = len(best_clique)
    primary_compatible = any(sim[0][j] >= threshold for j in best_clique if j != 0)

    max_size = max((len(c) for c in cliques), default=1)
    ambiguous = False
    if max_size >= 2:
        top = [c for c in cliques if len(c) == max_size]
        primary_tops = [set(c) for c in top if 0 in c]
        other_tops = [set(c) for c in top if 0 not in c]
        if primary_tops and any(o.isdisjoint(primary_tops[0]) for o in other_tops):
            ambiguous = True

    verdict: Verdict
    adopted_idx = 0
    outlier_netuid: int | None = None
    adopted_comp: set[int]
    if ambiguous:
        verdict = Verdict.INCONCLUSIVE
        adopted_comp = {0}
        notes.append("competing agreement groups of equal size — cannot decide")
    elif 0 in best_clique and best_size >= 2:
        verdict = Verdict.ACCEPTED
        adopted_idx = 0
        adopted_comp = set(best_clique)
        notes.append(f"primary SN{primary.netuid} supported by {len(best_clique) - 1} independent subnet(s)")
    elif best_size >= 2 and primary_compatible:
        # primary agrees with at least one member of the majority clique: the answer is
        # compatible with consensus, adopt the highest-quality consensus member
        verdict = Verdict.ACCEPTED
        adopted_idx = max((i for i in best_clique if i != 0), key=lambda i: (nodes[i].quality, -nodes[i].latency_ms))
        adopted_comp = set(best_clique) | {0}
        notes.append(
            f"primary SN{primary.netuid} is compatible with a {best_size}-subnet consensus; "
            f"adopted top-quality consensus answer SN{nodes[adopted_idx].netuid}"
        )
    elif best_size >= 2:
        verdict = Verdict.REPLACED
        adopted_idx = max(best_clique, key=lambda i: (nodes[i].quality, -nodes[i].latency_ms))
        adopted_comp = set(best_clique)
        outlier_netuid = primary.netuid
        notes.append(
            f"primary SN{primary.netuid} outvoted by a consensus of {best_size} independent subnet(s); "
            f"adopted SN{nodes[adopted_idx].netuid}"
        )
    else:
        verdict = Verdict.INCONCLUSIVE
        adopted_comp = {0}
        notes.append("no two sources agree above the threshold — inconclusive")

    adopted = nodes[adopted_idx]
    support = 1 if verdict in (Verdict.INCONCLUSIVE, Verdict.UNVERIFIED) else len(adopted_comp)

    edge_sims = [
        sim[i][j]
        for i in sorted(adopted_comp)
        for j in sorted(adopted_comp)
        if i < j
    ]
    mean_edge = sum(edge_sims) / len(edge_sims) if edge_sims else 0.0
    if verdict in (Verdict.ACCEPTED, Verdict.REPLACED) and support >= 2:
        confidence = 0.5 * mean_edge + 0.5 * (support / total_sources)
    else:
        confidence = 0.30
    confidence = max(0.0, min(1.0, confidence))

    checks: list[AgreementCheck] = []
    dissent_netuids: list[int] = []
    for idx in range(1, len(nodes)):
        v = nodes[idx]
        agrees = bool(verdict in (Verdict.ACCEPTED, Verdict.REPLACED) and idx in adopted_comp)
        checks.append(
            AgreementCheck(
                netuid=v.netuid,
                subnet_name=v.subnet_name,
                uid=v.uid,
                role=v.role,
                status=v.status,
                claims=list(v.claims),
                text=v.text,
                latency_ms=v.latency_ms,
                cost_tao=v.cost_tao,
                quality=v.quality,
                similarity_to_primary=sim[0][idx],
                similarity_to_adopted=jaccard(adopted.claims, v.claims),
                agrees_with_adopted=agrees,
            )
        )
        if not agrees and verdict in (Verdict.ACCEPTED, Verdict.REPLACED) and v.netuid != adopted.netuid:
            dissent_netuids.append(v.netuid)
    checks.extend(_failed_checks())

    return VerificationResult(
        verdict=verdict,
        support=support,
        total_checked=total_sources,
        confidence=confidence,
        threshold=threshold,
        checks=checks,
        adopted=adopted,
        outlier_netuid=outlier_netuid,
        dissent_netuids=sorted(set(dissent_netuids)),
        notes=notes,
        primary_similarity_to_adopted=jaccard(primary.claims, adopted.claims),
    )
