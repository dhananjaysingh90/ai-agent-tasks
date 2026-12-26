"""Search, page-fetch, and citation-verification tools."""

from __future__ import annotations

import html
import json
import math
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Protocol

from .models import CitationCheck, Source, VerificationReport

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "else", "for", "of",
    "to", "in", "on", "at", "by", "with", "as", "is", "are", "was", "were",
    "be", "been", "being", "it", "its", "this", "that", "these", "those",
    "how", "what", "when", "where", "why", "who", "which", "does", "do",
    "did", "can", "could", "should", "would", "may", "might", "from", "into",
    "about", "over", "under", "between", "compare", "vs", "versus",
}

DEFAULT_CORPUS_PATH = Path(__file__).resolve().parent.parent / "data" / "corpus.json"


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenizer with stopword filtering."""
    raw = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9_+-]*", text.lower())
    return [tok for tok in raw if len(tok) > 1 and tok not in STOPWORDS]


def make_snippet(content: str, query_tokens: set[str], max_chars: int = 260) -> str:
    """Select the sentence with highest query overlap as a concise snippet."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", content.strip()) if s.strip()]
    if not sentences:
        return content[:max_chars]
    best = max(
        sentences,
        key=lambda s: sum(1 for tok in tokenize(s) if tok in query_tokens),
    )
    if len(best) > max_chars:
        return best[: max_chars - 1].rstrip() + "…"
    return best


class SearchTool(Protocol):
    """Protocol implemented by all search backends."""

    name: str

    def search(self, query: str, top_k: int = 4) -> list[Source]:
        ...


class LocalCorpusSearchTool:
    """Zero-dependency BM25 search engine over a local JSON corpus."""

    name = "local_bm25_search"

    def __init__(self, corpus_path: Path | str | None = None) -> None:
        self.corpus_path = Path(corpus_path) if corpus_path else DEFAULT_CORPUS_PATH
        with self.corpus_path.open("r", encoding="utf-8") as fh:
            self._docs: list[dict[str, str]] = json.load(fh)
        self._doc_tokens: list[list[str]] = [
            tokenize(f"{d['title']} {d['title']} {d['content']}") for d in self._docs
        ]
        self._doc_lens = [len(toks) for toks in self._doc_tokens]
        self._avg_len = sum(self._doc_lens) / max(len(self._doc_lens), 1)
        self._df: Counter[str] = Counter()
        for toks in self._doc_tokens:
            for tok in set(toks):
                self._df[tok] += 1

    def get_document_by_id(self, doc_id: str) -> Source | None:
        for doc in self._docs:
            if doc["id"] == doc_id:
                return Source(
                    id=doc["id"],
                    title=doc["title"],
                    url=doc["url"],
                    publisher=doc.get("publisher", "Local Corpus"),
                    date=doc.get("date", "n/a"),
                    snippet=doc["content"][:240],
                    content=doc["content"],
                )
        return None

    def search(self, query: str, top_k: int = 4) -> list[Source]:
        q_tokens = tokenize(query)
        if not q_tokens:
            return []
        n_docs = len(self._docs)
        k1, b = 1.5, 0.75
        q_set = set(q_tokens)
        scored: list[tuple[float, dict[str, str]]] = []
        for idx, doc in enumerate(self._docs):
            tf = Counter(self._doc_tokens[idx])
            dl = self._doc_lens[idx]
            score = 0.0
            for term in q_set:
                freq = tf.get(term, 0)
                if freq == 0:
                    continue
                df = self._df.get(term, 0)
                idf = math.log(1 + (n_docs - df + 0.5) / (df + 0.5))
                denom = freq + k1 * (1 - b + b * dl / max(self._avg_len, 1.0))
                score += idf * (freq * (k1 + 1)) / denom
            if score > 0:
                scored.append((score, doc))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        results: list[Source] = []
        for score, doc in scored[:top_k]:
            results.append(
                Source(
                    id=doc["id"],
                    title=doc["title"],
                    url=doc["url"],
                    publisher=doc.get("publisher", "Local Corpus"),
                    date=doc.get("date", "n/a"),
                    snippet=make_snippet(doc["content"], q_set),
                    content=doc["content"],
                    score=round(score, 4),
                )
            )
        return results


class TavilySearchTool:
    """Live web search tool backed by Tavily REST API (stdlib urllib)."""

    name = "tavily_web_search"

    def __init__(self, api_key: str | None = None, timeout: float = 12.0) -> None:
        self.api_key = api_key or os.getenv("TAVILY_API_KEY", "")
        self.timeout = timeout

    def search(self, query: str, top_k: int = 4) -> list[Source]:
        if not self.api_key:
            raise RuntimeError("TAVILY_API_KEY is not configured.")
        payload = json.dumps(
            {"api_key": self.api_key, "query": query, "max_results": top_k}
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.tavily.com/search",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        sources: list[Source] = []
        for i, item in enumerate(data.get("results", [])[:top_k]):
            url = item.get("url", "")
            host = urllib.parse.urlparse(url).netloc or "Web"
            content = item.get("content", "")
            sources.append(
                Source(
                    id=f"web-{i}-{abs(hash(url)) % 100000}",
                    title=item.get("title", url),
                    url=url,
                    publisher=host,
                    date=item.get("published_date") or "web",
                    snippet=content[:260],
                    content=content,
                    score=float(item.get("score", 0.0)),
                )
            )
        return sources


class DuckDuckGoSearchTool:
    """Live search using DuckDuckGo Instant Answer JSON API (no API key)."""

    name = "duckduckgo_instant_search"

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    def search(self, query: str, top_k: int = 4) -> list[Source]:
        url = (
            "https://api.duckduckgo.com/?q="
            + urllib.parse.quote_plus(query)
            + "&format=json&no_redirect=1&no_html=1"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "ResearchAgent/1.0"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        results: list[Source] = []
        if data.get("AbstractText") and data.get("AbstractURL"):
            results.append(
                Source(
                    id="ddg-abstract",
                    title=data.get("Heading") or query,
                    url=data["AbstractURL"],
                    publisher=data.get("AbstractSource") or "DuckDuckGo",
                    date="web",
                    snippet=data["AbstractText"][:260],
                    content=data["AbstractText"],
                    score=1.0,
                )
            )
        for topic in data.get("RelatedTopics", []):
            if len(results) >= top_k:
                break
            if isinstance(topic, dict) and topic.get("Text") and topic.get("FirstURL"):
                results.append(
                    Source(
                        id=f"ddg-{len(results)}",
                        title=topic["Text"].split(" - ")[0][:90],
                        url=topic["FirstURL"],
                        publisher="DuckDuckGo",
                        date="web",
                        snippet=topic["Text"][:260],
                        content=topic["Text"],
                        score=0.7,
                    )
                )
        return results[:top_k]


class FetchSourceTool:
    """Fetches full document text from local corpus or HTTP(S) URLs."""

    name = "fetch_source"

    def __init__(
        self,
        local_tool: LocalCorpusSearchTool | None = None,
        allow_network: bool = False,
        max_chars: int = 3000,
        timeout: float = 8.0,
    ) -> None:
        self.local_tool = local_tool
        self.allow_network = allow_network
        self.max_chars = max_chars
        self.timeout = timeout

    def fetch(self, source: Source) -> str:
        if source.content:
            return source.content[: self.max_chars]
        if self.local_tool:
            doc = self.local_tool.get_document_by_id(source.id)
            if doc:
                return doc.content[: self.max_chars]
        if self.allow_network and source.url.startswith(("http://", "https://")):
            try:
                req = urllib.request.Request(
                    source.url, headers={"User-Agent": "ResearchAgent/1.0"}
                )
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    raw = resp.read(self.max_chars * 4).decode("utf-8", errors="ignore")
                cleaned = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
                cleaned = re.sub(r"<[^>]+>", " ", cleaned)
                cleaned = html.unescape(re.sub(r"\s+", " ", cleaned)).strip()
                return cleaned[: self.max_chars]
            except (urllib.error.URLError, TimeoutError, ValueError):
                return source.snippet
        return source.snippet


class CitationVerifierTool:
    """Verifies inline [n] citation references against retrieved sources."""

    name = "verify_citations"

    def verify(self, answer: str, sources: list[Source]) -> VerificationReport:
        by_index = {s.citation_index: s for s in sources}
        sentences = [
            s.strip()
            for s in re.split(r"(?<=[.!?])\s+|\n+", answer.strip())
            if s.strip() and not s.strip().startswith("#")
        ]

        checks: list[CitationCheck] = []
        invalid_global: set[int] = set()
        uncited: list[str] = []
        total_citations = 0
        valid_citations = 0

        for sent in sentences:
            markers = [int(m) for m in re.findall(r"\[(\d+)\]", sent)]
            if not markers:
                if len(tokenize(sent)) >= 5:
                    uncited.append(sent)
                continue

            total_citations += len(markers)
            invalid = [m for m in markers if m not in by_index]
            valid = [m for m in markers if m in by_index]
            valid_citations += len(valid)
            invalid_global.update(invalid)

            sent_clean = re.sub(r"\[\d+\]", "", sent)
            sent_tokens = set(tokenize(sent_clean))
            if valid and sent_tokens:
                combined_source_text = " ".join(
                    f"{by_index[idx].title} {by_index[idx].content} {by_index[idx].snippet}"
                    for idx in valid
                )
                source_tokens = set(tokenize(combined_source_text))
                overlap = len(sent_tokens & source_tokens) / len(sent_tokens)
            else:
                overlap = 0.0

            checks.append(
                CitationCheck(
                    sentence=sent,
                    citation_indices=markers,
                    invalid_indices=invalid,
                    grounding_score=round(overlap, 3),
                    is_supported=(not invalid and overlap >= 0.45),
                )
            )

        mean_score = (
            sum(c.grounding_score for c in checks) / len(checks) if checks else 0.0
        )
        return VerificationReport(
            total_citations_used=total_citations,
            valid_citations=valid_citations,
            invalid_indices=sorted(invalid_global),
            uncited_sentences=uncited,
            mean_grounding_score=round(mean_score, 3),
            checks=checks,
        )
