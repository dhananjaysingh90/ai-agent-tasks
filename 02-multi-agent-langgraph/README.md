# Multi-Agent Workflow with LangGraph

A stateful multi-agent orchestration pipeline that splits a complex task across **five specialised agents** that hand structured artifacts to each other through a typed `StateGraph` with **conditional routing**, a **bounded QA revision loop**, and **per-node checkpoints**.

- **Uses real `langgraph.graph.StateGraph` automatically** whenever `langgraph` is installed (`pip install -r requirements.txt`).
- **Runs zero-dependency out-of-the-box** using an API-compatible built-in `StateGraph` runtime (`multi_agent/compat_graph.py`) when `langgraph` is not installed, so anyone can execute and inspect the full workflow immediately.
- **Supports optional live LLM calls** via `OPENAI_API_KEY`, falling back cleanly to deterministic specialist agents offline.

## Agent Topology

```mermaid
flowchart LR
    START((START)) --> Planner["1. Planner Agent\n(Decompose brief & plan)"]
    Planner --> Researcher["2. Researcher Agent\n(Gather evidence & risks)"]
    Researcher --> Writer["3. Writer Agent\n(Draft & revise deliverable)"]
    Writer --> Reviewer["4. QA Reviewer Agent\n(Rubric score & feedback)"]
    Reviewer -->|revise & revisions < max| Writer
    Reviewer -->|approved or max reached| Editor["5. Editor Agent\n(Polish & executive summary)"]
    Editor --> END((END))
```

## Specialised Agents

| Agent | Role | Reads | Writes |
|---|---|---|---|
| `planner` | Task Planner | `task` | `plan`, `audience`, `subtasks` |
| `researcher` | Domain Researcher | `task`, `plan` | `research_notes`, `risks` |
| `writer` | Technical Writer | `plan`, `research_notes`, `review_feedback` | `draft`, `revision_count` |
| `reviewer` | QA Reviewer | `draft`, `plan`, `research_notes` | `review_score`, `review_passed`, `review_feedback` |
| `editor` | Final Editor | `draft`, `review_score`, `risks` | `final_output` |

## Quick Start

```bash
# Run offline demo (uses langgraph if installed, else built-in StateGraph)
python -m multi_agent.cli --task "Design a rollout plan for an AI customer support copilot"

# Inspect the Mermaid graph topology
python -m multi_agent.cli --show-graph

# Export JSON result and full state checkpoint trace
python -m multi_agent.cli \
  --task "Write an engineering RFC for adopting MCP across internal tools" \
  --max-revisions 2 \
  --format json \
  --save-trace workflow_trace.json

# Optional: install real LangGraph and force it
pip install -r requirements.txt
python -m multi_agent.cli --task "Build a RAG evaluation checklist" --engine langgraph

# Run unit tests
python -m unittest discover -s tests -v
```

## Project Structure

```text
02-multi-agent-langgraph/
├── multi_agent/
│   ├── __init__.py
│   ├── agents.py         # Planner, Researcher, Writer, Reviewer, Editor nodes
│   ├── cli.py            # Command-line runner and Mermaid diagram printer
│   ├── compat_graph.py   # Zero-dependency LangGraph-compatible StateGraph engine
│   ├── graph.py          # Graph construction, conditional routing, engine selector
│   ├── llm.py            # Optional OpenAI-compatible HTTP client
│   └── state.py          # TypedDict workflow state schema & handoff records
├── tests/
│   └── test_workflow.py  # Handoff, revision-loop, guardrail & checkpoint tests
├── .env.example
├── requirements.txt
└── README.md
```
