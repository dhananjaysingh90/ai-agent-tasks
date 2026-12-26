"""Graph assembly using real LangGraph when installed, else built-in StateGraph."""

from __future__ import annotations

from typing import Any

from .agents import (
    make_editor_node,
    make_planner_node,
    make_researcher_node,
    make_reviewer_node,
    make_writer_node,
)
from .llm import OptionalLLMClient
from .state import WorkflowState, initial_state

MERMAID_TOPOLOGY = """flowchart LR
    START((START)) --> planner
    planner --> researcher
    researcher --> writer
    writer --> reviewer
    reviewer -->|revise| writer
    reviewer -->|approve| editor
    editor --> END((END))"""


def _load_graph_backend(engine: str = "auto"):
    """Select real langgraph.graph if available & requested, otherwise compat_graph."""
    if engine in ("auto", "langgraph"):
        try:
            from langgraph.graph import END as lg_end  # type: ignore
            from langgraph.graph import StateGraph as lg_state_graph  # type: ignore

            return lg_state_graph, lg_end, "langgraph"
        except ImportError:
            if engine == "langgraph":
                raise RuntimeError(
                    "langgraph is not installed. Run `pip install langgraph` or use --engine auto."
                )
    from .compat_graph import END as compat_end
    from .compat_graph import StateGraph as compat_state_graph

    return compat_state_graph, compat_end, "builtin"


def route_after_review(state: WorkflowState) -> str:
    """Conditional edge: loop back to writer until approved or revision cap hit."""
    if state.get("review_passed", False):
        return "approve"
    if int(state.get("revision_count", 0)) <= int(state.get("max_revisions", 2)):
        return "revise"
    return "approve"


def build_workflow(engine: str = "auto", llm: OptionalLLMClient | None = None):
    """Compile and return (compiled_graph, selected_engine_name)."""
    graph_cls, end_sentinel, selected_engine = _load_graph_backend(engine)
    llm_client = llm if llm is not None else OptionalLLMClient()

    workflow = graph_cls(WorkflowState)
    workflow.add_node("planner", make_planner_node(llm_client))
    workflow.add_node("researcher", make_researcher_node(llm_client))
    workflow.add_node("writer", make_writer_node(llm_client))
    workflow.add_node("reviewer", make_reviewer_node())
    workflow.add_node("editor", make_editor_node())

    workflow.set_entry_point("planner")
    workflow.add_edge("planner", "researcher")
    workflow.add_edge("researcher", "writer")
    workflow.add_edge("writer", "reviewer")
    workflow.add_conditional_edges(
        "reviewer",
        route_after_review,
        {"revise": "writer", "approve": "editor"},
    )
    workflow.add_edge("editor", end_sentinel)

    return workflow.compile(), selected_engine


def run_workflow(
    task: str,
    max_revisions: int = 2,
    engine: str = "auto",
) -> tuple[WorkflowState, list[dict[str, Any]]]:
    """Execute the full multi-agent workflow and return (final_state, checkpoints)."""
    app, selected_engine = build_workflow(engine=engine)
    state = initial_state(task=task, max_revisions=max_revisions, engine=selected_engine)
    final_state = app.invoke(state)
    checkpoints = getattr(app, "checkpoints", [])
    return final_state, checkpoints
