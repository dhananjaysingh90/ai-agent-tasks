"""Answer synthesis backends: deterministic offline + OpenAI-compatible live."""

from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Protocol

from .models import Source
from .tools import tokenize


class Synthesizer(Protocol):
    """Protocol for synthesizing a cited answer from retrieved sources."""

    def synthesize(self, question: str, sources: list[Source]) -> str:
        ...


class DeterministicSynthesizer:
    """Offline extractive synthesizer that preserves exact source grounding."""

    def synthesize(self, question: str, sources: list[Source]) -> str:
        if not sources:
            return (
                "No relevant sources were found for this question, so no factual claims "
                "can be stated with confidence."
            )

        q_tokens = set(tokenize(question))
        candidate_sentences: list[tuple[float, str, int]] = []
        seen_normalized: set[str] = set()

        for src in sources:
            text = src.content or src.snippet
            for raw_sent in re.split(r"(?<=[.!?])\s+", text.strip()):
                sent = raw_sent.strip()
                if len(sent) < 25:
                    continue
                norm = re.sub(r"\W+", " ", sent.lower()).strip()
                if norm in seen_normalized:
                    continue
                seen_normalized.add(norm)
                tokens = set(tokenize(sent))
                overlap = len(tokens & q_tokens) / max(len(q_tokens), 1)
                score = overlap + (0.15 * min(src.score, 2.0))
                candidate_sentences.append((score, sent, src.citation_index))

        candidate_sentences.sort(key=lambda item: item[0], reverse=True)
        chosen: list[tuple[str, int]] = []
        per_source_count: dict[int, int] = {}
        for _, sent, idx in candidate_sentences:
            if len(chosen) >= 5:
                break
            if per_source_count.get(idx, 0) >= 2:
                continue
            chosen.append((sent, idx))
            per_source_count[idx] = per_source_count.get(idx, 0) + 1

        if not chosen:
            first = sources[0]
            return f"{first.snippet.rstrip('.')} [{first.citation_index}]."

        # Format concise, well-cited synthesis
        lines = []
        for sent, idx in chosen:
            clean = sent.rstrip(".")
            lines.append(f"{clean} [{idx}].")
        return " ".join(lines)


class OpenAICompatibleSynthesizer:
    """Calls any OpenAI-compatible /chat/completions endpoint via stdlib urllib."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
        self.base_url = (base_url or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.timeout = timeout

    def synthesize(self, question: str, sources: list[Source]) -> str:
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured.")
        source_block = "\n\n".join(
            f"[{s.citation_index}] {s.title} ({s.url})\n{(s.content or s.snippet)[:900]}"
            for s in sources
        )
        system_prompt = (
            "You are a careful research assistant. Answer the user's question using ONLY "
            "the provided sources. Cite every factual sentence inline using [1], [2], etc. "
            "Never invent citation numbers or facts not supported by the sources."
        )
        payload = json.dumps(
            {
                "model": self.model,
                "temperature": 0.1,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": f"Question: {question}\n\nSources:\n{source_block}",
                    },
                ],
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()
