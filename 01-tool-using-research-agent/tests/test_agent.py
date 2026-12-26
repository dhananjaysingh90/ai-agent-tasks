"""Unit and integration tests for Tool-Using Research Agent."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from research_agent.agent import ResearchAgent, decompose_queries
from research_agent.cli import main as cli_main
from research_agent.models import Source
from research_agent.tools import CitationVerifierTool, LocalCorpusSearchTool


class TestResearchAgent(unittest.TestCase):
    def test_query_decomposition_splits_comparison(self) -> None:
        queries = decompose_queries("Compare RAG vs fine-tuning for enterprise apps")
        self.assertGreaterEqual(len(queries), 2)
        self.assertIn("Compare RAG vs fine-tuning for enterprise apps", queries[0])

    def test_local_bm25_ranks_relevant_docs_first(self) -> None:
        tool = LocalCorpusSearchTool()
        hits = tool.search("Model Context Protocol JSON-RPC stdio security", top_k=3)
        self.assertTrue(hits)
        ids = [h.id for h in hits]
        self.assertTrue(any(i.startswith("doc-mcp") for i in ids))

    def test_agent_answers_with_valid_citations(self) -> None:
        agent = ResearchAgent(mode="offline", max_steps=3)
        report = agent.answer("How does RAG compare to fine-tuning in enterprise systems?")
        self.assertEqual(report.mode, "offline")
        self.assertGreaterEqual(len(report.sources), 2)
        self.assertGreater(report.verification.total_citations_used, 0)
        self.assertEqual(report.verification.invalid_indices, [])
        self.assertGreaterEqual(report.verification.mean_grounding_score, 0.7)
        self.assertEqual(report.confidence, "high")
        self.assertTrue(any(t.tool_name == "local_bm25_search" for t in report.trace))

    def test_verifier_detects_invalid_citation_marker(self) -> None:
        verifier = CitationVerifierTool()
        sources = [
            Source(
                id="s1",
                title="RAG Overview",
                url="https://example.org/rag",
                publisher="Test",
                date="2026-01-01",
                snippet="RAG retrieves external documents before answering queries.",
                content="RAG retrieves external documents before answering queries.",
                citation_index=1,
            )
        ]
        result = verifier.verify(
            "RAG retrieves external documents before answering queries [1]. "
            "Made up claim from nonexistent source [9].",
            sources,
        )
        self.assertEqual(result.invalid_indices, [9])
        self.assertEqual(result.total_citations_used, 2)
        self.assertEqual(result.valid_citations, 1)

    def test_agent_handles_no_matching_sources_gracefully(self) -> None:
        agent = ResearchAgent(mode="offline", max_steps=2)
        report = agent.answer("zzzznonexistentkeywordxyzq")
        self.assertEqual(report.sources, [])
        self.assertEqual(report.confidence, "low")
        self.assertIn("No relevant sources", report.answer)

    def test_max_steps_guardrail(self) -> None:
        agent = ResearchAgent(mode="offline", max_steps=1)
        report = agent.answer("RAG vs fine-tuning and MCP security")
        search_calls = [t for t in report.trace if t.tool_name == "local_bm25_search"]
        self.assertEqual(len(search_calls), 1)

    def test_cli_json_and_trace_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            trace_file = Path(tmp) / "trace.json"
            exit_code = cli_main(
                [
                    "--question",
                    "How to evaluate AI agents reliably?",
                    "--mode",
                    "offline",
                    "--format",
                    "json",
                    "--trace-out",
                    str(trace_file),
                ]
            )
            self.assertEqual(exit_code, 0)
            self.assertTrue(trace_file.exists())
            data = json.loads(trace_file.read_text(encoding="utf-8"))
            self.assertIn("verification", data)
            self.assertIn("trace", data)


if __name__ == "__main__":
    unittest.main()
