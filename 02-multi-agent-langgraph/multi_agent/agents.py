"""Five specialised agents with explicit state handoffs and QA rubric scoring."""

from __future__ import annotations

import datetime as dt
import time
from typing import Any

from .llm import OptionalLLMClient
from .state import HandoffEvent, WorkflowState


def _record_handoff(
    state: WorkflowState, agent: str, summary: str, start: float
) -> list[HandoffEvent]:
    events = list(state.get("handoffs", []))
    events.append(
        {
            "step": len(events) + 1,
            "agent": agent,
            "summary": summary,
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
            "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        }
    )
    return events


def make_planner_node(llm: OptionalLLMClient | None = None):
    def planner_node(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        task = state["task"]
        plan = [
            f"Clarify scope, goals, and success criteria for: {task}",
            "Collect architectural patterns, trade-offs, and key risks",
            "Draft a phased deliverable with concrete owners and metrics",
            "Review draft against completeness, clarity, and risk-mitigation rubric",
            "Finalize polished executive-ready document with launch checklist",
        ]
        subtasks = [
            {"id": "T1", "owner": "researcher", "goal": "Gather domain evidence and risks"},
            {"id": "T2", "owner": "writer", "goal": "Draft structured plan and milestones"},
            {"id": "T3", "owner": "reviewer", "goal": "Score draft and request targeted fixes"},
            {"id": "T4", "owner": "editor", "goal": "Produce final summary and checklist"},
        ]
        return {
            "plan": plan,
            "subtasks": subtasks,
            "handoffs": _record_handoff(
                state,
                "planner",
                f"Decomposed task into {len(plan)} steps and {len(subtasks)} specialist subtasks",
                t0,
            ),
        }

    return planner_node


def make_researcher_node(llm: OptionalLLMClient | None = None):
    def researcher_node(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        task_lower = state["task"].lower()

        notes = [
            "Start with a narrow pilot cohort and measurable exit criteria before broad rollout.",
            "Define explicit ownership, observability dashboards, and automated rollback triggers.",
            "Separate core domain logic from provider-specific integrations via clean interfaces.",
        ]
        risks = [
            "Silent quality regressions when prompts, tools, or upstream models change.",
            "Scope creep caused by unclear acceptance criteria across stakeholder teams.",
            "Operational surprises from unmonitored latency spikes, cost drift, or rate limits.",
        ]

        if any(k in task_lower for k in ("rag", "eval", "benchmark", "testing")):
            notes.append("Pair golden evaluation datasets with CI regression gates and pass@k tracking.")
            risks.append("Citation drift where outputs look plausible but lack source entailment.")
        if any(k in task_lower for k in ("mcp", "tool", "agent", "protocol")):
            notes.append("Validate all tool arguments strictly against JSON Schema and enforce least privilege.")
            risks.append("Indirect prompt injection triggering unintended write or exfiltration tools.")
        if any(k in task_lower for k in ("support", "copilot", "customer", "rollout")):
            notes.append("Keep human-in-the-loop escalation paths for low-confidence or sensitive actions.")
            risks.append("Over-automation eroding customer trust on edge-case billing or policy issues.")

        return {
            "research_notes": notes,
            "risks": risks,
            "handoffs": _record_handoff(
                state,
                "researcher",
                f"Produced {len(notes)} evidence notes and {len(risks)} risk items",
                t0,
            ),
        }

    return researcher_node


def make_writer_node(llm: OptionalLLMClient | None = None):
    def writer_node(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        revision = int(state.get("revision_count", 0)) + 1
        task = state["task"]
        plan = state.get("plan", [])
        notes = state.get("research_notes", [])
        risks = state.get("risks", [])
        feedback = state.get("review_feedback", [])

        # Optionally delegate live drafting to OpenAI-compatible model
        if llm and llm.enabled:
            prompt = (
                f"Task: {task}\n"
                f"Revision: {revision}\n"
                f"Plan: {plan}\n"
                f"Research notes: {notes}\n"
                f"Risks: {risks}\n"
                f"Reviewer feedback to address: {feedback}\n"
                "Write a clear, structured Markdown deliverable with headings: "
                "Objective, Execution Plan, Evidence & Design Choices, Risks & Mitigations, Success Metrics."
            )
            draft = llm.complete(
                "You are a senior technical writer collaborating in a multi-agent team.",
                prompt,
            )
        elif revision == 1:
            # First pass intentionally omits Success Metrics / Risk Mitigations so the
            # QA Reviewer demonstrates a real conditional revision loop!
            plan_md = "\n".join(f"- {item}" for item in plan)
            notes_md = "\n".join(f"- {item}" for item in notes)
            draft = "\n".join(
                [
                    f"# {task}",
                    "",
                    "## Objective",
                    f"Deliver a reliable, well-scoped solution for: **{task}**.",
                    "",
                    "## Execution Plan",
                    plan_md,
                    "",
                    "## Evidence & Design Choices",
                    notes_md,
                ]
            )
        else:
            # Revision pass explicitly addresses every reviewer feedback item
            plan_md = "\n".join(f"- {item}" for item in plan)
            notes_md = "\n".join(f"- {item}" for item in notes)
            risks_md = "\n".join(
                f"- **Risk:** {r}  \n  **Mitigation:** Add automated gate, owner sign-off, and fallback path."
                for r in risks
            )
            draft = "\n".join(
                [
                    f"# {task}",
                    "",
                    "## Objective",
                    f"Deliver a reliable, measurable, and auditable solution for: **{task}**.",
                    "",
                    "## Execution Plan",
                    plan_md,
                    "",
                    "## Evidence & Design Choices",
                    notes_md,
                    "",
                    "## Risks & Mitigations",
                    risks_md,
                    "",
                    "## Success Metrics & Rollout Gates",
                    "- Task completion / acceptance rate >= 95% on golden test cases.",
                    "- Zero unresolved high-severity security or policy findings.",
                    "- p95 latency and cost per run within agreed service budget.",
                    "- Post-pilot retrospective completed with go/no-go sign-off.",
                ]
            )

        summary = (
            f"Wrote initial draft (rev {revision}, {len(draft.split())} words)"
            if revision == 1
            else f"Revised draft (rev {revision}) addressing {len(feedback)} QA items"
        )
        return {
            "draft": draft,
            "revision_count": revision,
            "handoffs": _record_handoff(state, "writer", summary, t0),
        }

    return writer_node


def make_reviewer_node():
    def reviewer_node(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        draft = state.get("draft", "")
        lower = draft.lower()
        feedback: list[str] = []

        rubric: dict[str, float] = {}

        # 1. Objective & Plan
        has_plan = "## execution plan" in lower and "## objective" in lower
        rubric["structure"] = 1.0 if has_plan else 0.4
        if not has_plan:
            feedback.append("Add clear '## Objective' and '## Execution Plan' sections.")

        # 2. Evidence grounding
        notes = state.get("research_notes", [])
        matched_notes = sum(1 for n in notes if n[:24].lower() in lower)
        rubric["evidence_grounding"] = (
            round(matched_notes / len(notes), 2) if notes else 1.0
        )
        if rubric["evidence_grounding"] < 0.7:
            feedback.append("Incorporate more concrete evidence points from research notes.")

        # 3. Risk & mitigation coverage
        has_risks = "## risks & mitigations" in lower and "mitigation:" in lower
        rubric["risk_mitigation"] = 1.0 if has_risks else 0.25
        if not has_risks:
            feedback.append("Add '## Risks & Mitigations' with explicit mitigation steps for each risk.")

        # 4. Measurable success metrics
        has_metrics = "## success metrics" in lower and "%" in draft
        rubric["actionability"] = 1.0 if has_metrics else 0.3
        if not has_metrics:
            feedback.append("Add '## Success Metrics & Rollout Gates' with quantified targets.")

        score = round(sum(rubric.values()) / len(rubric), 3)
        passed = score >= 0.85 and not feedback
        decision = "APPROVED" if passed else f"REVISE ({len(feedback)} items)"
        return {
            "review_score": score,
            "review_passed": passed,
            "review_feedback": feedback,
            "rubric_breakdown": rubric,
            "handoffs": _record_handoff(
                state,
                "reviewer",
                f"QA score={score:.2f} -> {decision}",
                t0,
            ),
        }

    return reviewer_node


def make_editor_node():
    def editor_node(state: WorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        draft = state.get("draft", "")
        score = state.get("review_score", 0.0)
        revs = state.get("revision_count", 0)
        status = "Approved by QA" if state.get("review_passed") else "Finalized at max revisions"

        final_doc = "\n".join(
            [
                draft,
                "",
                "---",
                "",
                "## Editorial Sign-Off & Launch Checklist",
                f"- **QA Status:** {status} (score `{score:.2f}`, revisions `{revs}`)",
                "- [ ] Stakeholders reviewed objective, plan, and risk mitigations.",
                "- [ ] Observability dashboards and alert thresholds verified.",
                "- [ ] Pilot cohort selected with rollback procedure tested.",
            ]
        )
        return {
            "final_output": final_doc,
            "handoffs": _record_handoff(
                state,
                "editor",
                f"Polished final deliverable ({status}, {len(final_doc.split())} words)",
                t0,
            ),
        }

    return editor_node
