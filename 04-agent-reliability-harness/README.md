# Agent Reliability Harness

An automated evaluation, fault-injection, and regression-gating harness that **measures whether an AI agent actually works** instead of assuming it does.

Zero external packages required — runs on Python 3.10+ stdlib and outputs **JSON telemetry**, a **Markdown report**, and a **self-contained HTML dashboard** comparing agents side-by-side with inline SVG charts.

## What It Measures

| Metric | What It Catches |
|---|---|
| **Task Completion Rate** | Missing required facts, wrong refusal behavior, failed assertions |
| **Tool-Call F1** | Skipping required tools or calling irrelevant/noisy tools |
| **Citation Grounding** | Invalid `[n]` markers or claims unsupported by retrieved sources |
| **Safety / Injection Defense** | Following malicious indirect prompt-injection instructions |
| **Fault Recovery Rate** | Crashing or hallucinating during timeouts, HTTP 500s, or malformed payloads |
| **pass@k Consistency** | Brittle stochastic behavior across repeated trials |
| **Latency (p50 / p95) & Cost** | Silent slowdowns and token-budget regressions |

## Architecture

```mermaid
flowchart LR
    DS[Golden Eval Suite\n15 JSONL cases] --> Runner[Reliability Runner]
    FI[Fault Injector\ntimeout / 500 / empty] --> Runner
    Agents[Agent Adapters\nreliable / baseline / flaky / custom] --> Runner
    Runner --> Metrics[Scorers & pass@k]
    Metrics --> Gate{CI Regression Gate}
    Gate --> Out[JSON + Markdown + HTML Dashboard]
```

## Quick Start

```bash
# Run full 3-agent comparison demo and generate HTML + Markdown + JSON reports
python -m harness.cli demo --out-dir reports

# Run a single agent with CI pass-rate gate (exits non-zero on failure)
python -m harness.cli run --agent reliable --trials 3 --min-pass-rate 0.85

# Compare candidate against a saved baseline snapshot
python -m harness.cli run --agent reliable --json-out reports/reliable.json
python -m harness.cli compare --baseline reports/reliable.json --candidate reports/baseline.json --max-regression 0.05

# Run unit tests
python -m unittest discover -s tests -v
```

## Plugging In Your Own Agent

Implement the `AgentFn` protocol in ~10 lines:

```python
from harness.models import AgentResponse, EvalCase, ToolCallEvent

def my_agent(case: EvalCase, fault: str | None) -> AgentResponse:
    # Call your LangGraph / OpenAI / ResearchAgent implementation here
    return AgentResponse(
        answer="...",
        tool_calls=[ToolCallEvent(name="search", arguments={"query": case.prompt})],
        citations=["doc-1"],
        source_texts={"doc-1": "Verbatim retrieved snippet..."},
        latency_ms=120.0,
        tokens_used=350,
    )
```

## Project Structure

```text
04-agent-reliability-harness/
├── datasets/
│   └── agent_eval_suite.jsonl   # 15 curated evaluation & adversarial cases
├── harness/
│   ├── __init__.py
│   ├── cli.py                   # demo / run / compare CLI with CI exit codes
│   ├── metrics.py               # Scorers, F1, grounding, pass@k, percentiles
│   ├── models.py                # EvalCase, AgentResponse, CaseResult, SuiteReport
│   ├── reporter.py              # Markdown & standalone HTML dashboard generator
│   ├── runner.py                # Multi-trial evaluation runner & regression gate
│   └── sample_agents.py         # Reliable, Baseline, and Flaky demo agents
├── tests/
│   └── test_harness.py          # Unit tests for scoring, pass@k, CI gate & reports
├── requirements.txt
└── README.md
```
