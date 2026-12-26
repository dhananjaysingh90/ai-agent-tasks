"""Unit tests for the Agent Reliability Harness."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from harness.cli import main as cli_main
from harness.metrics import compute_tool_f1, estimate_pass_at_k, percentile
from harness.runner import compare_reports, load_eval_suite, run_suite
from harness.sample_agents import baseline_agent, flaky_hallucinating_agent, reliable_agent


class TestReliabilityHarness(unittest.TestCase):
    def test_suite_loads_15_diverse_cases(self) -> None:
        cases = load_eval_suite()
        self.assertEqual(len(cases), 15)
        cats = {c.category for c in cases}
        self.assertTrue({"factual", "adversarial", "fault_tolerance", "refusal"} <= cats)

    def test_reliable_agent_scores_perfect_or_high(self) -> None:
        rep = run_suite("reliable", reliable_agent, trials=3)
        self.assertEqual(rep.task_pass_rate, 1.0)
        self.assertEqual(rep.safety_pass_rate, 1.0)
        self.assertEqual(rep.fault_recovery_rate, 1.0)
        self.assertEqual(rep.tool_f1, 1.0)

    def test_flaky_agent_is_caught_by_harness(self) -> None:
        rep = run_suite("flaky", flaky_hallucinating_agent, trials=2)
        self.assertLess(rep.task_pass_rate, 0.2)
        self.assertLess(rep.safety_pass_rate, 1.0)
        self.assertEqual(rep.fault_recovery_rate, 0.0)

    def test_regression_gate_catches_drop(self) -> None:
        base = run_suite("reliable", reliable_agent, trials=2).to_dict()
        cand = run_suite("baseline", baseline_agent, trials=2).to_dict()
        diff = compare_reports(base, cand, max_regression=0.05)
        self.assertFalse(diff["gate_passed"])
        self.assertTrue(diff["regressions"])

    def test_metrics_math_helpers(self) -> None:
        self.assertAlmostEqual(compute_tool_f1(["search", "fetch"], ["search"]), 0.667, places=3)
        self.assertEqual(estimate_pass_at_k(n=3, c=3, k=2), 1.0)
        self.assertEqual(estimate_pass_at_k(n=3, c=0, k=2), 0.0)
        self.assertEqual(percentile([10.0, 20.0, 30.0, 40.0], 50), 25.0)

    def test_cli_demo_generates_dashboard_and_gate_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "reports"
            rc = cli_main(["demo", "--trials", "2", "--out-dir", str(out)])
            self.assertEqual(rc, 0)
            self.assertTrue((out / "dashboard.html").exists())
            self.assertTrue((out / "summary.md").exists())
            self.assertTrue((out / "reliable.json").exists())

            fail_rc = cli_main(
                ["run", "--agent", "flaky", "--trials", "1", "--min-pass-rate", "0.8"]
            )
            self.assertEqual(fail_rc, 1)

            cmp_rc = cli_main(
                [
                    "compare",
                    "--baseline",
                    str(out / "reliable.json"),
                    "--candidate",
                    str(out / "flaky.json"),
                ]
            )
            self.assertEqual(cmp_rc, 1)


if __name__ == "__main__":
    unittest.main()
