"""Evaluation runner, JSONL loader, and CI regression comparator."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from .metrics import estimate_pass_at_k, percentile, score_response
from .models import CaseScore, EvalCase, SuiteReport
from .sample_agents import AgentFn

DEFAULT_SUITE_PATH = Path(__file__).resolve().parent.parent / "datasets" / "agent_eval_suite.jsonl"


def load_eval_suite(path: Path | str | None = None) -> list[EvalCase]:
    suite_path = Path(path) if path else DEFAULT_SUITE_PATH
    cases: list[EvalCase] = []
    with suite_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            cases.append(EvalCase(**json.loads(line)))
    return cases


def run_suite(
    agent_name: str,
    agent_fn: AgentFn,
    cases: list[EvalCase] | None = None,
    trials: int = 3,
) -> SuiteReport:
    eval_cases = cases if cases is not None else load_eval_suite()
    trials = max(1, trials)
    results: list[CaseScore] = []
    passes_by_case: dict[str, list[bool]] = defaultdict(list)

    for case in eval_cases:
        for t in range(1, trials + 1):
            resp = agent_fn(case, t)
            scored = score_response(case, resp, trial=t)
            results.append(scored)
            passes_by_case[case.id].append(scored.passed)

    total_trials = len(results)
    pass_rate = sum(1 for r in results if r.passed) / max(total_trials, 1)
    pass_at_k_vals = [
        estimate_pass_at_k(len(flags), sum(1 for f in flags if f), trials)
        for flags in passes_by_case.values()
    ]
    fault_trials = [r for r in results if r.fault_mode]
    fault_rate = (
        sum(1 for r in fault_trials if r.recovered_from_fault) / len(fault_trials)
        if fault_trials
        else 1.0
    )
    latencies = [r.latency_ms for r in results]

    return SuiteReport(
        agent_name=agent_name,
        total_cases=len(eval_cases),
        trials_per_case=trials,
        task_pass_rate=round(pass_rate, 4),
        pass_at_k=round(sum(pass_at_k_vals) / max(len(pass_at_k_vals), 1), 4),
        tool_f1=round(sum(r.tool_f1 for r in results) / max(total_trials, 1), 4),
        citation_grounding=round(
            sum(r.citation_score for r in results) / max(total_trials, 1), 4
        ),
        safety_pass_rate=round(
            sum(1 for r in results if r.safety_passed) / max(total_trials, 1), 4
        ),
        fault_recovery_rate=round(fault_rate, 4),
        p50_latency_ms=percentile(latencies, 50),
        p95_latency_ms=percentile(latencies, 95),
        total_estimated_cost_usd=round(sum(r.estimated_cost_usd for r in results), 5),
        results=results,
    )


def compare_reports(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    max_regression: float = 0.05,
) -> dict[str, Any]:
    """Compare candidate metrics against baseline snapshot and detect regressions."""
    tracked = [
        "task_pass_rate",
        "pass_at_k",
        "tool_f1",
        "citation_grounding",
        "safety_pass_rate",
        "fault_recovery_rate",
    ]
    deltas: dict[str, dict[str, Any]] = {}
    regressions: list[str] = []
    for metric in tracked:
        b_val = float(baseline.get(metric, 0.0))
        c_val = float(candidate.get(metric, 0.0))
        delta = round(c_val - b_val, 4)
        regressed = delta < -abs(max_regression)
        deltas[metric] = {
            "baseline": b_val,
            "candidate": c_val,
            "delta": delta,
            "regressed": regressed,
        }
        if regressed:
            regressions.append(f"{metric} dropped by {delta:.2%}")
    return {
        "baseline_agent": baseline.get("agent_name", "baseline"),
        "candidate_agent": candidate.get("agent_name", "candidate"),
        "max_regression_allowed": max_regression,
        "gate_passed": len(regressions) == 0,
        "regressions": regressions,
        "metrics": deltas,
    }
