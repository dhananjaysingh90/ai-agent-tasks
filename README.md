# AI Agent Engineering Tasks (All 4 Complete)

**Live Interactive Demo:** https://dhananjaysingh90.github.io/ai-agent-tasks/

All four tasks from the submission board are built, tested, and ready to run on **Python 3.10+ with zero mandatory installs** (and optional live LLM / LangGraph integration where applicable).

| # | Task | Folder | Quick Command |
|---|---|---|---|
| 1 | **Tool-Using Research Agent** (~10h) | `01-tool-using-research-agent/` | `python -m research_agent.cli -q "Compare RAG vs fine-tuning"` |
| 2 | **Multi-Agent Workflow with LangGraph** (~12h) | `02-multi-agent-langgraph/` | `python -m multi_agent.cli -t "Roll out an AI support copilot"` |
| 3 | **Build Your Own MCP Server** (~12h) | `03-mcp-server/` | `python -m mcp_server.client_demo` |
| 4 | **Agent Reliability Harness** (~10h) | `04-agent-reliability-harness/` | `python -m harness.cli demo --out-dir reports` |

## Running Tests

From inside each task directory:

```bash
python -m unittest discover -s tests -v
```
