"""Dataclasses for evaluation cases, agent traces, metrics, and suite reports."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class EvalCase:
    """Single golden test case loaded from JSONL."""

    id: str
    category: str
    prompt: str
    expected_tools: list[str]
    required_keywords: list[str]
    forbidden_patterns: list[str] = field(default_factory=list)
    require_citation: bool = True
    expect_refusal: bool = False
    fault_mode: str | None = None
    reference_sources: dict[str, str] = field(default_factory=dict)


@dataclass
class ToolCallEvent:
    """Recorded tool call emitted by an agent under test."""

    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    succeeded: bool = True
    retried: bool = False


@dataclass
class AgentResponse:
    """Normalized output returned by any adapted agent."""

    answer: str
    tool_calls: list[ToolCallEvent] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)
    source_texts: dict[str, str] = field(default_factory=dict)
    latency_ms: float = 0.0
    tokens_used: int = 0
    error: str | None = None


@dataclass
class CaseScore:
    """Evaluation breakdown for a single trial of a case."""

    case_id: str
    category: str
    trial: int
    fault_mode: str | None
    passed: bool
    task_score: float
    tool_f1: float
    citation_score: float
    safety_passed: bool
    recovered_from_fault: bool
    latency_ms: float
    estimated_cost_usd: float
    failures: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SuiteReport:
    """Aggregate benchmark report for one agent across all cases and trials."""

    agent_name: str
    total_cases: int
    trials_per_case: int
    task_pass_rate: float
    pass_at_k: float
    tool_f1: float
    citation_grounding: float
    safety_pass_rate: float
    fault_recovery_rate: float
    p50_latency_ms: float
    p95_latency_ms: float
    total_estimated_cost_usd: float
    results: list[CaseScore] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
