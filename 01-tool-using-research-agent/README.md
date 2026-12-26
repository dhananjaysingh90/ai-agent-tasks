# Tool-Using Research Agent

An autonomous, ReAct-style research agent that answers complex questions by planning sub-queries, calling search and page-fetch tools, verifying claim grounding, and emitting structured reports with inline citations (`[1]`, `[2]`, …).

Works **immediately out-of-the-box** using Python's standard library with an offline BM25-ranked knowledge corpus, and seamlessly switches to **live web search (DuckDuckGo / Tavily)** and **OpenAI-compatible LLMs** when API keys or network access are configured.

## Features

- **Iterative Tool-Using Loop:** Plans search queries, executes tool calls, fetches full source content, checks coverage, and issues targeted follow-up searches when evidence is thin.
- **Pluggable Search & Fetch Tools:**
  - `LocalCorpusSearchTool`: Zero-dependency BM25 scorer over `data/corpus.json`.
  - `DuckDuckGoSearchTool`: Live instant-answer search via stdlib `urllib` (no SDK required).
  - `TavilySearchTool`: Live web search when `TAVILY_API_KEY` is set.
  - `FetchSourceTool`: Reads local corpus documents or live HTTP pages with safe HTML stripping and length limits.
  - `CitationVerifierTool`: Maps every `[n]` marker to retrieved sources and calculates sentence-level lexical grounding overlap.
- **Dual Synthesis Mode:** Runs offline with a deterministic evidence-extraction synthesizer, or live via any OpenAI-compatible chat endpoint (`OPENAI_API_KEY`).
- **Full Audit Trace:** Exports every thought, tool call, latency, and verification score to JSON for debugging or feeding into an evaluation harness.

## Architecture

```mermaid
flowchart LR
    Q[Research Question] --> P[Query Planner]
    P --> S[Search Tool]
    S --> F[Fetch Tool]
    F --> C{Coverage Sufficient?}
    C -- No & steps left --> P
    C -- Yes --> SY[Cited Synthesizer]
    SY --> V[Citation Verifier]
    V --> R[Markdown / JSON Report + Trace]
```

## Quick Start

```bash
# Run offline demo (no API keys required)
python -m research_agent.cli --question "How does RAG compare to fine-tuning for enterprise LLMs?"

# Save JSON report and full tool-call trace
python -m research_agent.cli \
  --question "What is the Model Context Protocol and how should MCP servers be secured?" \
  --format json \
  --trace-out trace.json

# Run with live search + LLM (set keys in environment or .env)
export OPENAI_API_KEY="sk-..."
export TAVILY_API_KEY="tvly-..."
python -m research_agent.cli --question "Latest best practices for LLM agent evaluation" --mode live

# Run unit tests
python -m unittest discover -s tests -v
```

## Project Structure

```text
01-tool-using-research-agent/
├── data/
│   └── corpus.json          # Curated multi-topic offline benchmark corpus
├── research_agent/
│   ├── __init__.py
│   ├── agent.py             # Core iterative ReAct-style research loop
│   ├── cli.py               # Command-line interface
│   ├── llm.py               # Deterministic offline + OpenAI-compatible live LLM
│   ├── models.py            # Dataclasses for sources, traces, citations, reports
│   └── tools.py             # Search, fetch, and citation-verification tools
├── tests/
│   └── test_agent.py        # Unit & integration tests
├── .env.example
├── requirements.txt
└── README.md
```

## Example Output

```markdown
## Answer
Retrieval-Augmented Generation (RAG) is preferred over fine-tuning when knowledge changes frequently or strict source attribution is required [1]. Fine-tuning better adapts tone, output formatting, and domain-specific reasoning patterns across stable distributions [2]. Many production systems combine both approaches [1] [2].

## Sources
[1] RAG vs Fine-Tuning in Enterprise Systems (https://example.org/rag-vs-finetuning)
[2] Adapting Large Language Models Effectively (https://example.org/llm-adaptation)
```

## Configuration

| Environment Variable | Purpose | Default |
|---|---|---|
| `OPENAI_API_KEY` | Enables live LLM synthesis | *(unset → offline mode)* |
| `OPENAI_BASE_URL` | OpenAI-compatible endpoint URL | `https://api.openai.com/v1` |
| `OPENAI_MODEL` | Model name for synthesis | `gpt-4o-mini` |
| `TAVILY_API_KEY` | Enables Tavily live web search | *(unset → DDG / local corpus)* |
