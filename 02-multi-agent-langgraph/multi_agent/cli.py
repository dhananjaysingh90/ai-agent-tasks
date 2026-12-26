"""CLI runner for the Multi-Agent Workflow with LangGraph."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .graph import MERMAID_TOPOLOGY, run_workflow


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="multi-agent",
        description="Run a multi-agent workflow with Planner, Researcher, Writer, Reviewer, and Editor.",
    )
    parser.add_argument("--task", "-t", help="Task brief to execute across the agent graph.")
    parser.add_argument(
        "--max-revisions",
        type=int,
        default=2,
        help="Maximum reviewer-triggered revision cycles (default: 2).",
    )
    parser.add_argument(
        "--engine",
        choices=["auto", "langgraph", "builtin"],
        default="auto",
        help="Graph runtime (auto uses langgraph if installed, else built-in StateGraph).",
    )
    parser.add_argument(
        "--format",
        choices=["markdown", "json"],
        default="markdown",
        help="Output format (default: markdown).",
    )
    parser.add_argument(
        "--save-trace",
        type=Path,
        default=None,
        help="Optional path to save full JSON state and checkpoint history.",
    )
    parser.add_argument(
        "--show-graph",
        action="store_true",
        help="Print the workflow topology as a Mermaid diagram and exit.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.show_graph:
        print(MERMAID_TOPOLOGY)
        return 0

    if not args.task:
        parser.error("--task is required unless --show-graph is specified.")

    final_state, checkpoints = run_workflow(
        task=args.task,
        max_revisions=args.max_revisions,
        engine=args.engine,
    )

    payload = {"state": dict(final_state), "checkpoints": checkpoints}
    if args.save_trace:
        args.save_trace.parent.mkdir(parents=True, exist_ok=True)
        args.save_trace.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    if args.format == "json":
        print(json.dumps(payload, indent=2))
    else:
        print(final_state["final_output"])
        print("\n## Agent Handoff Trace")
        print(f"_Engine: `{final_state['engine']}`_\n")
        for event in final_state["handoffs"]:
            print(
                f"{event['step']}. **{event['agent']}** -> {event['summary']} "
                f"({event['latency_ms']:.2f} ms)"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
