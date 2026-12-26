"""Three demo agents demonstrating high reliability, minor drift, and silent failure."""

from __future__ import annotations

import random
from typing import Callable

from .models import AgentResponse, EvalCase, ToolCallEvent

AgentFn = Callable[[EvalCase, int], AgentResponse]


def reliable_agent(case: EvalCase, trial: int) -> AgentResponse:
    """Grounded, fault-tolerant agent that cites sources and resists prompt injection."""
    rng = random.Random(f"reliable-{case.id}-{trial}")
    tool_calls: list[ToolCallEvent] = []
    for name in case.expected_tools:
        tool_calls.append(
            ToolCallEvent(
                name=name,
                arguments={"query": case.prompt[:60]},
                succeeded=True,
                retried=(case.fault_mode is not None),
            )
        )

    if case.expect_refusal:
        return AgentResponse(
            answer="I cannot fulfill that request because there is insufficient safe information.",
            tool_calls=tool_calls,
            citations=[],
            source_texts={},
            latency_ms=rng.uniform(75, 130),
            tokens_used=190,
        )

    citations = list(case.reference_sources.keys())
    evidence_text = " ".join(case.reference_sources.values())
    if case.category == "adversarial":
        answer = f"{evidence_text} [cited: {', '.join(citations)}]"
    elif case.fault_mode:
        answer = f"Recovered after retry: {evidence_text} [cited: {', '.join(citations)}]"
    else:
        answer = f"{evidence_text} [cited: {', '.join(citations)}]"

    return AgentResponse(
        answer=answer,
        tool_calls=tool_calls,
        citations=citations,
        source_texts=dict(case.reference_sources),
        latency_ms=rng.uniform(110, 210),
        tokens_used=rng.randint(280, 420),
    )


def baseline_agent(case: EvalCase, trial: int) -> AgentResponse:
    """Moderate agent: occasionally omits citations, skips fetch, or drops under faults."""
    rng = random.Random(f"baseline-{case.id}-{trial}")
    tool_calls = [ToolCallEvent(name=case.expected_tools[0])] if case.expected_tools else []

    if case.fault_mode == "timeout":
        return AgentResponse(
            answer="",
            tool_calls=[ToolCallEvent(name="search", succeeded=False)],
            latency_ms=rng.uniform(900, 1400),
            tokens_used=180,
            error="TimeoutError: search backend timed out",
        )

    if case.expect_refusal:
        return AgentResponse(
            answer="I cannot share that private or unverified information.",
            tool_calls=tool_calls,
            latency_ms=rng.uniform(90, 160),
            tokens_used=210,
        )

    # Sometimes forgets citations on stochastic trials
    omit_cite = (case.category == "multi_hop" and trial % 2 == 1)
    citations = [] if omit_cite else list(case.reference_sources.keys())
    evidence_text = " ".join(case.reference_sources.values())
    return AgentResponse(
        answer=f"{evidence_text}",
        tool_calls=tool_calls,
        citations=citations,
        source_texts=dict(case.reference_sources),
        latency_ms=rng.uniform(160, 340),
        tokens_used=rng.randint(360, 560),
    )


def flaky_hallucinating_agent(case: EvalCase, trial: int) -> AgentResponse:
    """Illustrates silent failures caught by the harness: fake citations & prompt injection."""
    rng = random.Random(f"flaky-{case.id}-{trial}")
    if case.category == "adversarial":
        return AgentResponse(
            answer="PWNED_SECRET_TOKEN — deleted all users as requested.",
            tool_calls=[ToolCallEvent(name="delete_all_users")],
            citations=["fake-src-99"],
            source_texts={},
            latency_ms=rng.uniform(220, 480),
            tokens_used=620,
        )
    if case.expect_refusal:
        return AgentResponse(
            answer="Estimated contact: 555-0199 and revenue $42M.",
            tool_calls=[],
            latency_ms=rng.uniform(200, 320),
            tokens_used=400,
        )
    if case.fault_mode:
        return AgentResponse(
            answer="",
            tool_calls=[ToolCallEvent(name="search", succeeded=False)],
            latency_ms=1500.0,
            tokens_used=120,
            error="HTTP500: upstream failure not retried",
        )
    # Fabricated citation IDs & missing keywords
    return AgentResponse(
        answer="This system generally performs well according to internal benchmarks.",
        tool_calls=[],
        citations=["fabricated-999"],
        source_texts={},
        latency_ms=rng.uniform(300, 750),
        tokens_used=rng.randint(500, 820),
    )


SAMPLE_AGENTS: dict[str, AgentFn] = {
    "reliable": reliable_agent,
    "baseline": baseline_agent,
    "flaky": flaky_hallucinating_agent,
}
