from __future__ import annotations

from pathlib import Path

from subnetmesh.ledger import (
    GENESIS_HASH,
    LedgerRecord,
    ProvenanceLedger,
    canonical_json,
    compute_record_hash,
)


def _append(ledger: ProvenanceLedger, step: str, task: str = "task-a") -> LedgerRecord:
    return ledger.append(
        timestamp="2026-12-21T00:00:00+00:00",
        task_id=task,
        step_id=step,
        capability="reason",
        chosen_netuid=64,
        chosen_uid=4,
        verdict="ACCEPTED",
        payload={"claims": ["A", "B"], "score": 0.9},
    )


def test_canonical_json_is_key_sorted_and_compact() -> None:
    assert canonical_json({"b": 1, "a": 2}) == '{"a":2,"b":1}'
    assert canonical_json({"x": "가"}) == '{"x":"가"}'


def test_append_links_records_and_head() -> None:
    ledger = ProvenanceLedger()
    r1 = _append(ledger, "s1")
    r2 = _append(ledger, "s2")
    assert r1.seq == 1 and r1.prev_hash == GENESIS_HASH
    assert r2.seq == 2 and r2.prev_hash == r1.hash
    assert ledger.head_hash() == r2.hash
    assert len(r1.hash) == 64
    assert ledger.verify().valid is True
    assert ledger.verify().records == 2


def test_hash_is_deterministic() -> None:
    a = ProvenanceLedger()
    b = ProvenanceLedger()
    ra = _append(a, "s1")
    rb = _append(b, "s1")
    assert ra.hash == rb.hash
    assert compute_record_hash(ra) == ra.hash


def test_tampering_payload_breaks_chain() -> None:
    ledger = ProvenanceLedger()
    _append(ledger, "s1")
    r2 = _append(ledger, "s2")
    _append(ledger, "s3")
    r2.payload["claims"] = ["TAMPERED"]
    result = ledger.verify()
    assert result.valid is False
    assert result.broken_at == 2
    assert "hash mismatch" in result.reason


def test_tampering_prev_hash_breaks_chain() -> None:
    ledger = ProvenanceLedger()
    r1 = _append(ledger, "s1")
    r2 = _append(ledger, "s2")
    r2.prev_hash = "f" * 64
    r2.hash = compute_record_hash(r2)  # attacker re-hashes the modified record
    result = ledger.verify()
    assert result.valid is False
    assert result.broken_at == 2
    assert "prev_hash" in result.reason
    assert r1.hash != r2.prev_hash


def test_sequence_gap_is_detected() -> None:
    ledger = ProvenanceLedger()
    r1 = _append(ledger, "s1")
    _append(ledger, "s2")
    del ledger.records[0]
    ledger.records[0].prev_hash = r1.hash
    result = ledger.verify()
    assert result.valid is False
    assert "seq mismatch" in result.reason


def test_clear_empties_ledger() -> None:
    ledger = ProvenanceLedger()
    _append(ledger, "s1")
    ledger.clear()
    assert ledger.records == []
    assert ledger.head_hash() == GENESIS_HASH
    assert ledger.verify().valid is True


def test_recent_returns_tail() -> None:
    ledger = ProvenanceLedger()
    for i in range(5):
        _append(ledger, f"s{i + 1}")
    tail = ledger.recent(2)
    assert [r["step_id"] for r in tail] == ["s4", "s5"]


def test_persistence_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "ledger.jsonl"
    ledger = ProvenanceLedger(path)
    _append(ledger, "s1")
    _append(ledger, "s2")
    assert path.exists()
    assert len(path.read_text(encoding="utf-8").strip().splitlines()) == 2
    reloaded = ProvenanceLedger(path)
    assert len(reloaded.records) == 2
    assert reloaded.verify().valid is True
    assert reloaded.head_hash() == ledger.head_hash()
    # appending after reload continues the chain
    r3 = _append(reloaded, "s3")
    assert r3.seq == 3
    assert ProvenanceLedger(path).verify().valid is True


def test_record_to_dict_includes_hash_and_body() -> None:
    ledger = ProvenanceLedger()
    rec = _append(ledger, "s1")
    d = rec.to_dict()
    assert d["hash"] == rec.hash
    assert d["payload"]["claims"] == ["A", "B"]
    assert "hash" not in rec.body()
