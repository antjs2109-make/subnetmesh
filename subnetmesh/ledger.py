"""Hash-chained provenance ledger.

Every executed step appends one record containing the routing decision, all
attempts, the verification result and the adopted output.  Each record commits to
its predecessor's hash, so any edit, reorder or deletion breaks the chain and is
detected by ``verify()``.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

GENESIS_HASH = "0" * 64


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


@dataclass
class LedgerRecord:
    seq: int
    prev_hash: str
    timestamp: str
    task_id: str
    step_id: str
    capability: str
    chosen_netuid: int
    chosen_uid: int
    verdict: str
    payload: dict[str, Any]
    hash: str = ""

    def body(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "prev_hash": self.prev_hash,
            "timestamp": self.timestamp,
            "task_id": self.task_id,
            "step_id": self.step_id,
            "capability": self.capability,
            "chosen_netuid": self.chosen_netuid,
            "chosen_uid": self.chosen_uid,
            "verdict": self.verdict,
            "payload": self.payload,
        }

    def to_dict(self) -> dict[str, Any]:
        out = self.body()
        out["hash"] = self.hash
        return out


def compute_record_hash(record: LedgerRecord) -> str:
    return hashlib.sha256(canonical_json(record.body()).encode("utf-8")).hexdigest()


@dataclass
class LedgerVerification:
    valid: bool
    records: int
    broken_at: int | None
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "records": self.records,
            "broken_at": self.broken_at,
            "reason": self.reason,
        }


@dataclass
class ProvenanceLedger:
    path: Path | None = None
    records: list[LedgerRecord] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.path is not None and self.path.exists():
            self._load()

    def _load(self) -> None:
        assert self.path is not None
        loaded: list[LedgerRecord] = []
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                data: dict[str, Any] = json.loads(line)
                rec = LedgerRecord(
                    seq=int(data["seq"]),
                    prev_hash=str(data["prev_hash"]),
                    timestamp=str(data["timestamp"]),
                    task_id=str(data["task_id"]),
                    step_id=str(data["step_id"]),
                    capability=str(data["capability"]),
                    chosen_netuid=int(data["chosen_netuid"]),
                    chosen_uid=int(data["chosen_uid"]),
                    verdict=str(data["verdict"]),
                    payload=dict(data["payload"]),
                    hash=str(data.get("hash", "")),
                )
                loaded.append(rec)
        self.records = loaded

    def append(
        self,
        *,
        timestamp: str,
        task_id: str,
        step_id: str,
        capability: str,
        chosen_netuid: int,
        chosen_uid: int,
        verdict: str,
        payload: dict[str, Any],
    ) -> LedgerRecord:
        seq = len(self.records) + 1
        prev_hash = self.records[-1].hash if self.records else GENESIS_HASH
        rec = LedgerRecord(
            seq=seq,
            prev_hash=prev_hash,
            timestamp=timestamp,
            task_id=task_id,
            step_id=step_id,
            capability=capability,
            chosen_netuid=chosen_netuid,
            chosen_uid=chosen_uid,
            verdict=verdict,
            payload=payload,
        )
        rec.hash = compute_record_hash(rec)
        self.records.append(rec)
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(canonical_json(rec.to_dict()) + "\n")
        return rec

    def head_hash(self) -> str:
        return self.records[-1].hash if self.records else GENESIS_HASH

    def verify(self) -> LedgerVerification:
        prev = GENESIS_HASH
        for i, rec in enumerate(self.records):
            expected_seq = i + 1
            if rec.seq != expected_seq:
                return LedgerVerification(False, len(self.records), rec.seq, f"seq mismatch at position {expected_seq}")
            if rec.prev_hash != prev:
                return LedgerVerification(False, len(self.records), rec.seq, "prev_hash does not link to previous record")
            if compute_record_hash(rec) != rec.hash:
                return LedgerVerification(False, len(self.records), rec.seq, "record hash mismatch (payload was modified)")
            prev = rec.hash
        return LedgerVerification(True, len(self.records), None, "chain intact")

    def clear(self) -> None:
        self.records.clear()
        if self.path is not None and self.path.exists():
            self.path.unlink()

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        return [r.to_dict() for r in self.records[-limit:]]
