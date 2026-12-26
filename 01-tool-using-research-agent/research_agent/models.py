"""Data models for the Tool-Using Research Agent."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Source:
    """A single retrieved document or web page."""

    id: str
    title: str
    url: str
    publisher: str
    date: str
    snippet: str
    content: str = ""
    score: float = 0.0
    citation_index: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ToolCallRecord:
    """Audit record for one tool invocation."""

    step: int
    tool_name: str
    arguments: dict[str, Any]
    summary: str
    result_count: int
    latency_ms: float
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CitationCheck:
    """Verification status for an inline citation sentence."""

    sentence: str
    citation_indices: list[int]
    invalid_indices: list[int]
    grounding_score: float
    is_supported: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class VerificationReport:
    """Aggregate citation integrity summary."""

    total_citations_used: int
    valid_citations: int
    invalid_indices: list[int]
    uncited_sentences: list[str]
    mean_grounding_score: float
    checks: list[CitationCheck] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResearchReport:
    """Final structured output returned by ResearchAgent."""

    question: str
    mode: str
    answer: str
    sources: list[Source]
    queries_used: list[str]
    trace: list[ToolCallRecord]
    verification: VerificationReport
    total_latency_ms: float
    confidence: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "mode": self.mode,
            "answer": self.answer,
            "sources": [s.to_dict() for s in self.sources],
            "queries_used": self.queries_used,
            "trace": [t.to_dict() for t in self.trace],
            "verification": self.verification.to_dict(),
            "total_latency_ms": round(self.total_latency_ms, 2),
            "confidence": self.confidence,
        }

    def to_markdown(self) -> str:
        lines = [
            f"# Research Report",
            "",
            f"**Question:** {self.question}",
            f"**Mode:** `{self.mode}` | **Confidence:** `{self.confidence}` | "
            f"**Latency:** `{self.total_latency_ms:.1f} ms` | **Queries:** {len(self.queries_used)}",
            "",
            "## Answer",
            "",
            self.answer,
            "",
            "## Sources",
            "",
        ]
        if not self.sources:
            lines.append("_No sources retrieved._")
        else:
            for src in self.sources:
                lines.append(
                    f"[{src.citation_index}] **{src.title}** — {src.publisher} ({src.date})  \n"
                    f"    {src.url}"
                )
        lines.extend(
            [
                "",
                "## Citation Verification",
                "",
                f"- Inline citations used: `{self.verification.total_citations_used}` "
                f"(valid: `{self.verification.valid_citations}`)",
                f"- Mean grounding score: `{self.verification.mean_grounding_score:.2f}`",
                f"- Invalid citation markers: `{self.verification.invalid_indices or 'None'}`",
                f"- Uncited factual sentences: `{len(self.verification.uncited_sentences)}`",
                "",
                "## Tool Trace",
                "",
            ]
        )
        for step in self.trace:
            status = f"ERROR: {step.error}" if step.error else f"{step.result_count} results"
            lines.append(
                f"{step.step}. `{step.tool_name}`({step.arguments}) -> {status} "
                f"({step.latency_ms:.1f} ms)"
            )
        return "\n".join(lines)
