"""Command-line interface for SubnetMesh.

    python -m subnetmesh demo
    python -m subnetmesh run "Research the latest Bittensor inference costs" --scenario adversarial
    python -m subnetmesh serve --port 8000
    python -m subnetmesh bench --seeds 15
    python -m subnetmesh ledger-verify ledger.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from subnetmesh import __version__
from subnetmesh.benchmark import render_markdown, run_benchmark, write_reports
from subnetmesh.catalog import APP_NAME, SAMPLE_TASKS
from subnetmesh.ledger import ProvenanceLedger
from subnetmesh.models import Policy, TaskResult
from subnetmesh.orchestrator import Orchestrator

SCENARIO_CHOICES = ["calm", "degraded", "outage", "adversarial"]


def _policy_from_args(args: argparse.Namespace) -> Policy:
    return Policy(
        quality=args.quality,
        reliability=0.15,
        latency=args.latency,
        cost=args.cost,
        verify=not args.no_verify,
        max_attempts=args.max_attempts,
    )


def _print_result(result: TaskResult) -> None:
    s = result.summary
    print(f"\n{APP_NAME} · task {result.task_id} · scenario={result.scenario} · seed={result.seed}")
    print(f"Task: {result.task}")
    print(
        f"Summary: steps {s['completed_steps']}/{s['steps']} · distinct subnets {s['distinct_subnet_count']} "
        f"· verified {s['verified_steps']} · latency {s['total_latency_ms']:.0f} ms · cost {s['total_cost_tao']:.4f} τ"
    )
    if s["outliers_flagged"]:
        print(f"Outliers flagged: {', '.join('SN' + str(n) for n in s['outliers_flagged'])}")
    if s["quarantined"]:
        print(f"Quarantined: {', '.join('SN' + str(n) for n in s['quarantined'])}")
    for sr in result.steps:
        v = sr.verification
        verdict = v.verdict.value if v is not None else "NO_VERIFY"
        prim = f"SN{sr.primary.netuid}·uid{sr.primary.uid}" if sr.primary else "none"
        adopted = f"SN{sr.adopted.netuid}·uid{sr.adopted.uid}" if sr.adopted else "none"
        support = f"{v.support}/{v.total_checked}" if v is not None else "-"
        conf = f"{v.confidence:.2f}" if v is not None else "-"
        print(
            f"  [{sr.step_id}] {sr.title:<22} primary={prim:<12} adopted={adopted:<12} "
            f"verdict={verdict:<12} support={support:<5} conf={conf:<5} "
            f"lat={sr.step_latency_ms:.0f}ms cost={sr.step_cost_tao:.4f}τ"
        )
        if len(sr.attempts) > 1 or any(not a.ok for a in sr.attempts):
            print("      attempts: " + ", ".join(f"SN{a.netuid}·uid{a.uid}:{a.status.value}" for a in sr.attempts))
        if v is not None:
            for note in v.notes:
                print(f"      · {note}")
            checks = ", ".join(
                f"SN{c.netuid}({c.role},{c.status.value},sim={c.similarity_to_adopted:.2f})" for c in v.checks
            )
            if checks:
                print(f"      checks: {checks}")
    print(f"Ledger head: {result.ledger_head}")


def _cmd_run(args: argparse.Namespace) -> int:
    ledger_path = Path(args.ledger) if args.ledger else None
    runtime = Orchestrator(ledger_path=ledger_path)
    result = runtime.run_task(
        args.task,
        scenario_name=args.scenario,
        seed=args.seed,
        policy=_policy_from_args(args),
    )
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        _print_result(result)
        print(f"Ledger verification: {runtime.ledger.verify().to_dict()}")
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    runtime = Orchestrator()
    print(f"{APP_NAME} v{__version__} — offline deterministic demo (no network calls)")
    tasks = [t["text"] for t in SAMPLE_TASKS[:2]]
    runs = [
        ("calm", tasks[0]),
        ("adversarial", tasks[0]),
        ("outage", tasks[1]),
    ]
    for scen, task in runs:
        result = runtime.run_task(task, scenario_name=scen, seed=args.seed, policy=Policy())
        _print_result(result)
    verification = runtime.ledger.verify()
    print(
        f"\nProvenance ledger: {verification.records} records, valid={verification.valid} "
        f"({verification.reason}), head={runtime.ledger.head_hash()[:16]}…"
    )
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("subnetmesh.api:app", host=args.host, port=args.port, log_level="warning")
    return 0


def _cmd_bench(args: argparse.Namespace) -> int:
    bench = run_benchmark(seeds=args.seeds)
    json_path, md_path = write_reports(bench, Path(args.out_dir))
    print(render_markdown(bench))
    print(f"\nWrote {json_path} and {md_path}")
    return 0


def _cmd_ledger_verify(args: argparse.Namespace) -> int:
    path = Path(args.path)
    ledger = ProvenanceLedger(path if path.exists() else None)
    result = ledger.verify()
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0 if result.valid else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="subnetmesh", description=f"{APP_NAME} — Bittensor multi-subnet agent router")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="run one agent task through the router + verifier")
    run_p.add_argument("task", help="natural-language task")
    run_p.add_argument("--scenario", choices=SCENARIO_CHOICES, default="calm")
    run_p.add_argument("--seed", type=int, default=7)
    run_p.add_argument("--quality", type=float, default=0.50)
    run_p.add_argument("--latency", type=float, default=0.25)
    run_p.add_argument("--cost", type=float, default=0.25)
    run_p.add_argument("--max-attempts", type=int, default=3)
    run_p.add_argument("--no-verify", action="store_true", help="disable cross-subnet verification")
    run_p.add_argument("--ledger", default="", help="append ledger records to this JSONL file")
    run_p.add_argument("--json", action="store_true", help="emit full JSON result")
    run_p.set_defaults(func=_cmd_run)

    demo_p = sub.add_parser("demo", help="run calm, adversarial and outage demo tasks")
    demo_p.add_argument("--seed", type=int, default=7)
    demo_p.set_defaults(func=_cmd_demo)

    serve_p = sub.add_parser("serve", help="serve the web console + REST API")
    serve_p.add_argument("--host", default="127.0.0.1")
    serve_p.add_argument("--port", type=int, default=8000)
    serve_p.set_defaults(func=_cmd_serve)

    bench_p = sub.add_parser("bench", help="run the reproducible simulator benchmark")
    bench_p.add_argument("--seeds", type=int, default=15)
    bench_p.add_argument("--out-dir", default="reports")
    bench_p.set_defaults(func=_cmd_bench)

    ver_p = sub.add_parser("ledger-verify", help="verify a hash-chained ledger JSONL file")
    ver_p.add_argument("path")
    ver_p.set_defaults(func=_cmd_ledger_verify)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    func = args.func
    result: int = func(args)
    return result


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
