"""CLI for the Agent Reliability Harness (run / demo / compare)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .reporter import render_markdown, write_reports
from .runner import compare_reports, load_eval_suite, run_suite
from .sample_agents import SAMPLE_AGENTS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reliability-harness",
        description="Measure whether an AI agent actually works with evals, fault injection, and CI gates.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_demo = sub.add_parser("demo", help="Benchmark all 3 sample agents and generate HTML/MD reports.")
    p_demo.add_argument("--trials", type=int, default=3)
    p_demo.add_argument("--out-dir", type=Path, default=Path("reports"))

    p_run = sub.add_parser("run", help="Evaluate one agent with optional CI pass-rate gate.")
    p_run.add_argument("--agent", choices=sorted(SAMPLE_AGENTS.keys()), default="reliable")
    p_run.add_argument("--trials", type=int, default=3)
    p_run.add_argument("--suite", type=Path, default=None)
    p_run.add_argument("--json-out", type=Path, default=None)
    p_run.add_argument("--min-pass-rate", type=float, default=0.0)

    p_cmp = sub.add_parser("compare", help="Compare candidate JSON report against a baseline snapshot.")
    p_cmp.add_argument("--baseline", type=Path, required=True)
    p_cmp.add_argument("--candidate", type=Path, required=True)
    p_cmp.add_argument("--max-regression", type=float, default=0.05)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "demo":
        cases = load_eval_suite()
        reports = [
            run_suite(name, fn, cases=cases, trials=args.trials)
            for name, fn in SAMPLE_AGENTS.items()
        ]
        paths = write_reports(reports, args.out_dir)
        for rep in reports:
            (args.out_dir / f"{rep.agent_name}.json").write_text(
                json.dumps(rep.to_dict(), indent=2), encoding="utf-8"
            )
        print(render_markdown(reports))
        print(f"\nGenerated: {paths['markdown']} and {paths['html']}")
        return 0

    if args.command == "run":
        cases = load_eval_suite(args.suite)
        rep = run_suite(args.agent, SAMPLE_AGENTS[args.agent], cases=cases, trials=args.trials)
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(rep.to_dict(), indent=2), encoding="utf-8")
        print(render_markdown([rep]))
        if rep.task_pass_rate < args.min_pass_rate:
            print(
                f"\nCI GATE FAILED: pass_rate={rep.task_pass_rate:.1%} < min={args.min_pass_rate:.1%}"
            )
            return 1
        return 0

    if args.command == "compare":
        base = json.loads(args.baseline.read_text(encoding="utf-8"))
        cand = json.loads(args.candidate.read_text(encoding="utf-8"))
        diff = compare_reports(base, cand, max_regression=args.max_regression)
        print(json.dumps(diff, indent=2))
        return 0 if diff["gate_passed"] else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
