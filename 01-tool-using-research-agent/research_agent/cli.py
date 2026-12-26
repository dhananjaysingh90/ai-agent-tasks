"""Command-line interface for the Tool-Using Research Agent."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .agent import ResearchAgent


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="research-agent",
        description="Answer a research question by calling search tools and citing sources.",
    )
    parser.add_argument(
        "--question",
        "-q",
        required=True,
        help="Research question to investigate.",
    )
    parser.add_argument(
        "--mode",
        choices=["auto", "offline", "live"],
        default="auto",
        help="Execution mode (default: auto-detect API keys, else offline corpus).",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=4,
        help="Maximum search tool steps allowed (default: 4).",
    )
    parser.add_argument(
        "--format",
        choices=["markdown", "json"],
        default="markdown",
        help="Output format (default: markdown).",
    )
    parser.add_argument(
        "--trace-out",
        type=Path,
        default=None,
        help="Optional path to save the full JSON report and tool-call trace.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    agent = ResearchAgent(mode=args.mode, max_steps=args.max_steps)
    report = agent.answer(args.question)

    if args.trace_out:
        args.trace_out.parent.mkdir(parents=True, exist_ok=True)
        args.trace_out.write_text(
            json.dumps(report.to_dict(), indent=2), encoding="utf-8"
        )

    if args.format == "json":
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(report.to_markdown())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
