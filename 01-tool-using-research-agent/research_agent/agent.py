"""Core iterative ReAct-style ResearchAgent."""

from __future__ import annotations

import os
import re
import time
from typing import Any

from .llm import DeterministicSynthesizer, OpenAICompatibleSynthesizer, Synthesizer
from .models import ResearchReport, Source, ToolCallRecord
from .tools import (
    CitationVerifierTool,
    DuckDuckGoSearchTool,
    FetchSourceTool,
    LocalCorpusSearchTool,
    SearchTool,
    TavilySearchTool,
    tokenize,
)


def decompose_queries(question: str) -> list[str]:
    """Generate an initial query plus targeted follow-up sub-queries."""
    cleaned = question.strip().rstrip("?")
    queries = [cleaned]

    # Split multi-part questions ("X vs Y", "X and Y")
    if re.search(r"\b(vs|versus|compare)\b", cleaned, flags=re.I):
        parts = re.split(r"\b(?:vs\.?|versus|compare|with|and)\b", cleaned, flags=re.I)
        for part in parts:
            tokens = tokenize(part)
            if len(tokens) >= 1:
                sub = " ".join(tokens[:5])
                if sub and sub.lower() != cleaned.lower():
                    queries.append(sub)
    elif " and " in cleaned.lower():
        for part in re.split(r"\band\b", cleaned, flags=re.I):
            tokens = tokenize(part)
            if len(tokens) >= 2:
                queries.append(" ".join(tokens[:6]))

    # Deduplicate preserving order
    seen: set[str] = set()
    unique: list[str] = []
    for q in queries:
        key = q.lower().strip()
        if key and key not in seen:
            seen.add(key)
            unique.append(q.strip())
    return unique[:4]


class ResearchAgent:
    """Answers a question by calling search/fetch tools and citing sources."""

    def __init__(
        self,
        search_tool: SearchTool | None = None,
        fetch_tool: FetchSourceTool | None = None,
        synthesizer: Synthesizer | None = None,
        verifier: CitationVerifierTool | None = None,
        max_steps: int = 4,
        min_sources: int = 2,
        mode: str = "auto",
    ) -> None:
        self.mode = self._resolve_mode(mode)
        local_tool = LocalCorpusSearchTool()

        if search_tool is not None:
            self.search_tool = search_tool
        elif self.mode == "live":
            if os.getenv("TAVILY_API_KEY"):
                self.search_tool = TavilySearchTool()
            else:
                self.search_tool = DuckDuckGoSearchTool()
        else:
            self.search_tool = local_tool

        self.fetch_tool = fetch_tool or FetchSourceTool(
            local_tool=local_tool, allow_network=(self.mode == "live")
        )
        if synthesizer is not None:
            self.synthesizer = synthesizer
        elif self.mode == "live" and os.getenv("OPENAI_API_KEY"):
            self.synthesizer = OpenAICompatibleSynthesizer()
        else:
            self.synthesizer = DeterministicSynthesizer()

        self.verifier = verifier or CitationVerifierTool()
        self.max_steps = max(1, max_steps)
        self.min_sources = max(1, min_sources)

    @staticmethod
    def _resolve_mode(requested: str) -> str:
        req = requested.lower()
        if req == "live":
            return "live"
        if req == "offline":
            return "offline"
        if os.getenv("OPENAI_API_KEY") or os.getenv("TAVILY_API_KEY"):
            return "live"
        return "offline"

    def _call_search(
        self, step: int, query: str, top_k: int, trace: list[ToolCallRecord]
    ) -> list[Source]:
        t0 = time.perf_counter()
        error: str | None = None
        results: list[Source] = []
        try:
            results = self.search_tool.search(query, top_k=top_k)
        except Exception as exc:  # pragma: no cover - defensive fallback
            error = f"{type(exc).__name__}: {exc}"
        latency = (time.perf_counter() - t0) * 1000.0
        trace.append(
            ToolCallRecord(
                step=step,
                tool_name=getattr(self.search_tool, "name", "search"),
                arguments={"query": query, "top_k": top_k},
                summary=f"Retrieved {len(results)} candidate sources",
                result_count=len(results),
                latency_ms=round(latency, 2),
                error=error,
            )
        )
        return results

    def _call_fetch(
        self, step: int, source: Source, trace: list[ToolCallRecord]
    ) -> None:
        t0 = time.perf_counter()
        error: str | None = None
        try:
            source.content = self.fetch_tool.fetch(source)
        except Exception as exc:  # pragma: no cover - defensive fallback
            error = f"{type(exc).__name__}: {exc}"
        latency = (time.perf_counter() - t0) * 1000.0
        trace.append(
            ToolCallRecord(
                step=step,
                tool_name=self.fetch_tool.name,
                arguments={"source_id": source.id, "url": source.url},
                summary=f"Fetched {len(source.content)} chars",
                result_count=1 if source.content else 0,
                latency_ms=round(latency, 2),
                error=error,
            )
        )

    def answer(self, question: str) -> ResearchReport:
        start_time = time.perf_counter()
        trace: list[ToolCallRecord] = []
        queries_used: list[str] = []
        seen_urls: set[str] = set()
        sources: list[Source] = []
        step = 0

        planned_queries = decompose_queries(question)
        for query in planned_queries:
            if step >= self.max_steps:
                break
            step += 1
            queries_used.append(query)
            hits = self._call_search(step, query, top_k=4, trace=trace)
            for hit in hits:
                if hit.url in seen_urls:
                    continue
                seen_urls.add(hit.url)
                sources.append(hit)
                if len(sources) >= 5:
                    break
            if len(sources) >= max(self.min_sources, 3) and step >= 2:
                break

        # Assign stable 1-based citation indices & fetch full text for top sources
        for idx, src in enumerate(sources, start=1):
            src.citation_index = idx
            if not src.content:
                step += 1
                self._call_fetch(step, src, trace)

        # Synthesize grounded answer
        answer_text = self.synthesizer.synthesize(question, sources)

        # Verify inline citations
        step += 1
        t0 = time.perf_counter()
        verification = self.verifier.verify(answer_text, sources)
        trace.append(
            ToolCallRecord(
                step=step,
                tool_name=self.verifier.name,
                arguments={"source_count": len(sources)},
                summary=(
                    f"Valid {verification.valid_citations}/{verification.total_citations_used}, "
                    f"mean_grounding={verification.mean_grounding_score:.2f}"
                ),
                result_count=len(verification.checks),
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )
        )

        # Confidence label based on evidence coverage + grounding
        if (
            len(sources) >= 2
            and not verification.invalid_indices
            and verification.mean_grounding_score >= 0.7
        ):
            confidence = "high"
        elif len(sources) >= 1 and verification.mean_grounding_score >= 0.45:
            confidence = "medium"
        else:
            confidence = "low"

        total_ms = (time.perf_counter() - start_time) * 1000.0
        return ResearchReport(
            question=question,
            mode=self.mode,
            answer=answer_text,
            sources=sources,
            queries_used=queries_used,
            trace=trace,
            verification=verification,
            total_latency_ms=round(total_ms, 2),
            confidence=confidence,
        )
