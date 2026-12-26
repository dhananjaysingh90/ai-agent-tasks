"""Zero-dependency, API-compatible subset of langgraph.graph.StateGraph."""

from __future__ import annotations

import copy
from typing import Any, Callable

END = "__end__"
START = "__start__"

NodeFn = Callable[[dict[str, Any]], dict[str, Any]]
RouterFn = Callable[[dict[str, Any]], str]


class CompiledStateGraph:
    """Runnable compiled state graph with checkpoint snapshots."""

    def __init__(
        self,
        entry_point: str,
        nodes: dict[str, NodeFn],
        edges: dict[str, str],
        conditional_edges: dict[str, tuple[RouterFn, dict[str, str]]],
        max_steps: int = 25,
    ) -> None:
        self._entry_point = entry_point
        self._nodes = nodes
        self._edges = edges
        self._conditional_edges = conditional_edges
        self._max_steps = max_steps
        self.checkpoints: list[dict[str, Any]] = []

    def invoke(self, initial: dict[str, Any]) -> dict[str, Any]:
        state = copy.deepcopy(initial)
        self.checkpoints = []
        current = self._entry_point
        steps = 0

        while current != END:
            steps += 1
            if steps > self._max_steps:
                raise RuntimeError(
                    f"StateGraph exceeded max_steps={self._max_steps}; possible cycle."
                )
            if current not in self._nodes:
                raise KeyError(f"Unknown graph node: {current!r}")

            update = self._nodes[current](state)
            if update:
                state.update(update)

            self.checkpoints.append(
                {
                    "step": steps,
                    "node": current,
                    "keys_updated": sorted(update.keys()) if update else [],
                    "revision_count": state.get("revision_count", 0),
                    "review_score": state.get("review_score", 0.0),
                }
            )

            if current in self._conditional_edges:
                router, mapping = self._conditional_edges[current]
                branch = router(state)
                if branch not in mapping:
                    raise KeyError(
                        f"Conditional router from {current!r} returned unmapped branch {branch!r}"
                    )
                current = mapping[branch]
            elif current in self._edges:
                current = self._edges[current]
            else:
                current = END

        return state


class StateGraph:
    """Minimal LangGraph-compatible StateGraph builder."""

    def __init__(self, state_schema: type[Any]) -> None:
        self._state_schema = state_schema
        self._nodes: dict[str, NodeFn] = {}
        self._edges: dict[str, str] = {}
        self._conditional_edges: dict[str, tuple[RouterFn, dict[str, str]]] = {}
        self._entry_point: str | None = None

    def add_node(self, name: str, fn: NodeFn) -> "StateGraph":
        if name in self._nodes:
            raise ValueError(f"Duplicate node name: {name!r}")
        self._nodes[name] = fn
        return self

    def set_entry_point(self, name: str) -> "StateGraph":
        self._entry_point = name
        return self

    def add_edge(self, source: str, target: str) -> "StateGraph":
        if source == START:
            self._entry_point = target
        else:
            self._edges[source] = target
        return self

    def add_conditional_edges(
        self, source: str, router: RouterFn, path_map: dict[str, str]
    ) -> "StateGraph":
        self._conditional_edges[source] = (router, path_map)
        return self

    def compile(self, max_steps: int = 25) -> CompiledStateGraph:
        if not self._entry_point or self._entry_point not in self._nodes:
            raise ValueError("Graph entry point must reference a registered node.")
        return CompiledStateGraph(
            entry_point=self._entry_point,
            nodes=dict(self._nodes),
            edges=dict(self._edges),
            conditional_edges=dict(self._conditional_edges),
            max_steps=max_steps,
        )
