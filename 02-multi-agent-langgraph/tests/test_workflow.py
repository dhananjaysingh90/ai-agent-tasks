"""Unit tests for the Multi-Agent Workflow with LangGraph."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from multi_agent.cli import main as cli_main
from multi_agent.compat_graph import END, StateGraph
from multi_agent.graph import run_workflow


class TestMultiAgentWorkflow(unittest.TestCase):
    def test_workflow_executes_revision_loop_and_approves(self) -> None:
        state, checkpoints = run_workflow(
            task="Design a rollout plan for an AI support copilot",
            max_revisions=2,
            engine="builtin",
        )
        agents = [h["agent"] for h in state["handoffs"]]
        self.assertEqual(
            agents,
            ["planner", "researcher", "writer", "reviewer", "writer", "reviewer", "editor"],
        )
        self.assertTrue(state["review_passed"])
        self.assertGreaterEqual(state["review_score"], 0.85)
        self.assertEqual(state["revision_count"], 2)
        self.assertIn("## Risks & Mitigations", state["final_output"])
        self.assertIn("## Success Metrics & Rollout Gates", state["final_output"])
        self.assertEqual(len(checkpoints), 7)

    def test_zero_max_revisions_terminates_cleanly(self) -> None:
        state, _ = run_workflow(
            task="Write an RFC for adopting MCP internally",
            max_revisions=0,
            engine="builtin",
        )
        agents = [h["agent"] for h in state["handoffs"]]
        self.assertEqual(agents, ["planner", "researcher", "writer", "reviewer", "editor"])
        self.assertFalse(state["review_passed"])
        self.assertIn("Finalized at max revisions", state["final_output"])

    def test_domain_specific_research_notes(self) -> None:
        state, _ = run_workflow(
            task="Build an MCP server and RAG evaluation benchmark",
            engine="builtin",
        )
        combined = " ".join(state["research_notes"] + state["risks"]).lower()
        self.assertIn("json schema", combined)
        self.assertIn("citation drift", combined)

    def test_compat_graph_guards_infinite_cycles(self) -> None:
        g = StateGraph(dict)
        g.add_node("loop", lambda s: {"n": s.get("n", 0) + 1})
        g.set_entry_point("loop")
        g.add_edge("loop", "loop")
        app = g.compile(max_steps=5)
        with self.assertRaises(RuntimeError):
            app.invoke({"n": 0})

    def test_compat_graph_simple_edge_to_end(self) -> None:
        g = StateGraph(dict)
        g.add_node("only", lambda s: {"done": True})
        g.set_entry_point("only")
        g.add_edge("only", END)
        out = g.compile().invoke({})
        self.assertTrue(out["done"])

    def test_cli_save_trace_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            trace = Path(tmp) / "trace.json"
            rc = cli_main(
                [
                    "--task",
                    "Plan a RAG migration",
                    "--engine",
                    "builtin",
                    "--format",
                    "json",
                    "--save-trace",
                    str(trace),
                ]
            )
            self.assertEqual(rc, 0)
            data = json.loads(trace.read_text(encoding="utf-8"))
            self.assertIn("state", data)
            self.assertIn("checkpoints", data)


if __name__ == "__main__":
    unittest.main()
