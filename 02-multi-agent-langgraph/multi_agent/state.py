"""Shared typed state passed between specialised agents."""

from __future__ import annotations

from typing import Any, TypedDict


class HandoffEvent(TypedDict):
    """Audit entry emitted every time a node completes work."""

    step: int
    agent: str
    summary: str
    latency_ms: float
    timestamp: str


class WorkflowState(TypedDict, total=False):
    """Typed shared state for the multi-agent pipeline."""

    task: str
    max_revisions: int
    audience: str
    plan: list[str]
    subtasks: list[dict[str, str]]
    research_notes: list[str]
    risks: list[str]
    draft: str
    revision_count: int
    review_score: float
    review_passed: bool
    review_feedback: list[str]
    rubric_breakdown: dict[str, float]
    final_output: str
    engine: str
    handoffs: list[HandoffEvent]
    metadata: dict[str, Any]


def initial_state(task: str, max_revisions: int = 2, engine: str = "builtin") -> WorkflowState:
    """Create a fresh typed initial state dict."""
    return {
        "task": task.strip(),
        "max_revisions": max(0, max_revisions),
        "audience": "Engineering & Product Leadership",
        "plan": [],
        "subtasks": [],
        "research_notes": [],
        "risks": [],
        "draft": "",
        "revision_count": 0,
        "review_score": 0.0,
        "review_passed": False,
        "review_feedback": [],
        "rubric_breakdown": {},
        "final_output": "",
        "engine": engine,
        "handoffs": [],
        "metadata": {},
    }
