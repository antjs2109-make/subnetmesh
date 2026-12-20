from __future__ import annotations

import json
from pathlib import Path

import pytest

from subnetmesh.cli import build_parser, main

TASK = "Research the latest Bittensor inference subnet costs and summarize them in a one-page procurement brief."


def _json_from_output(out: str) -> dict[str, object]:
    start = out.index("{")
    end = out.rindex("}") + 1
    data: dict[str, object] = json.loads(out[start:end])
    return data


def test_parser_requires_command() -> None:
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args([])


def test_version_action(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "SubnetMesh 1.0.0" in capsys.readouterr().out


def test_run_json_output(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["run", TASK, "--scenario", "adversarial", "--seed", "1", "--json"])
    assert code == 0
    data = _json_from_output(capsys.readouterr().out)
    assert data["scenario"] == "adversarial"
    summary = data["summary"]
    assert isinstance(summary, dict)
    assert summary["verified_steps"] >= 3


def test_run_human_output(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["run", TASK, "--scenario", "calm", "--seed", "1"])
    assert code == 0
    out = capsys.readouterr().out
    assert "SubnetMesh · task" in out
    assert "Summary: steps 4/4" in out
    assert "Ledger verification:" in out
    assert "'valid': True" in out


def test_run_with_ledger_file_and_verify(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ledger = tmp_path / "ledger.jsonl"
    assert main(["run", "Explain fallback routing", "--seed", "2", "--ledger", str(ledger)]) == 0
    capsys.readouterr()
    assert ledger.exists()
    code = main(["ledger-verify", str(ledger)])
    assert code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["valid"] is True
    assert report["records"] >= 3
    # tamper a record -> exit 1
    lines = ledger.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[0])
    record["payload"]["output"]["claims"] = ["TAMPERED"]
    lines[0] = json.dumps(record, ensure_ascii=False)
    ledger.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert main(["ledger-verify", str(ledger)]) == 1
    tampered = json.loads(capsys.readouterr().out)
    assert tampered["valid"] is False
    assert tampered["broken_at"] == 1


def test_run_no_verify_flag(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", TASK, "--seed", "1", "--no-verify", "--json"]) == 0
    data = _json_from_output(capsys.readouterr().out)
    summary = data["summary"]
    assert isinstance(summary, dict)
    assert summary["verified_steps"] == 0


def test_demo_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["demo", "--seed", "1"]) == 0
    out = capsys.readouterr().out
    assert "offline deterministic demo" in out
    assert "scenario=adversarial" in out
    assert "Provenance ledger:" in out
    assert "valid=True" in out


def test_bench_command_writes_reports(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["bench", "--seeds", "1", "--out-dir", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "# SubnetMesh benchmark" in out
    assert (tmp_path / "bench.json").exists()
    assert (tmp_path / "bench.md").exists()
    data = json.loads((tmp_path / "bench.json").read_text(encoding="utf-8"))
    assert data["seeds"] == 1
