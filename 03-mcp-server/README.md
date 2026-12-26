# Build Your Own MCP Server

A complete, standards-compliant **Model Context Protocol (MCP)** server (`2024-11-05`) implemented in pure Python over **stdio JSON-RPC 2.0**, exposing a real persistent capability: a **Personal Engineering Knowledge Base & Task Tracker** backed by **SQLite** (with FTS5 full-text search and graceful LIKE fallback).

Because it uses only the Python standard library (`sqlite3`, `json`, `sys`, `re`), it starts instantly in **Claude Desktop, Cursor, VS Code, or Antigravity** with zero external dependencies to install.

## Architecture

```mermaid
sequenceDiagram
    participant Client as AI Client (Claude / Cursor / Demo)
    participant Server as MCP Server (stdio JSON-RPC 2.0)
    participant DB as SQLite Knowledge & Task DB

    Client->>Server: initialize (protocolVersion: 2024-11-05)
    Server-->>Client: capabilities (tools, resources, prompts)
    Client->>Server: notifications/initialized
    Client->>Server: tools/list
    Server-->>Client: 7 typed JSON-Schema tools
    Client->>Server: tools/call (kb_search_notes)
    Server->>DB: Parameterized FTS5 / LIKE query
    DB-->>Server: Ranked note matches
    Server-->>Client: Tool result content[]
    Client->>Server: resources/read (kb://stats/overview)
    Server-->>Client: Live workspace JSON metrics
```

## Capabilities Exposed

### Tools (8)
| Tool | Description |
|---|---|
| `kb_create_note` | Create a persistent knowledge note with title, body, and tags |
| `kb_search_notes` | Ranked full-text search across notes with optional tag filter |
| `kb_get_note` | Fetch a single note by numeric ID |
| `kb_delete_note` | Delete a note by ID |
| `task_create` | Create a tracked engineering task (priority, due date, optional linked note) |
| `task_list` | List tasks filtered by status (`open`, `in_progress`, `done`) or priority |
| `task_update_status` | Update a task's status (`open` / `in_progress` / `done`) |
| `workspace_summary` | Workspace analytics: note count, task breakdown, top tags, overdue tasks |

### Resources & Resource Templates
- `kb://notes/index` — JSON index of all notes
- `kb://tasks/open` — JSON list of open/in-progress tasks
- `kb://stats/overview` — Workspace overview metrics
- `kb://notes/{id}` — Individual note resource template

### Prompts
- `daily_standup` — Generates a standup prompt grounded in live DB tasks
- `summarize_topic` — Pulls matching notes for a topic and builds a structured synthesis prompt

## Security & Reliability Practices

- **Strict stdout/stderr separation:** Only newline-delimited JSON-RPC frames ever touch `stdout`; all logs go to `stderr`.
- **Parameterized SQL everywhere:** Eliminates SQL injection across all queries and search terms.
- **Schema validation:** Every tool call validates required keys, types, enums, and length limits before executing.
- **Proper JSON-RPC error codes:** `-32700` (parse error), `-32600` (invalid request), `-32601` (method not found), `-32602` (invalid params), `-32603` (internal error).

## Quick Start

```bash
# Run the live end-to-end stdio client demo (spawns server.py as a subprocess)
python -m mcp_server.client_demo

# Launch the MCP server directly with a seeded database
python -m mcp_server.server --db ./data/workspace.db --seed

# Run unit & subprocess integration tests
python -m unittest discover -s tests -v
```

## Connect to Claude Desktop / Cursor / VS Code

Copy the entry from [`mcp_config.example.json`](mcp_config.example.json) into your client's MCP configuration file:

```json
{
  "mcpServers": {
    "knowledge-tasks": {
      "command": "python",
      "args": ["-m", "mcp_server.server", "--db", "workspace.db", "--seed"],
      "cwd": "/ABSOLUTE/PATH/TO/03-mcp-server"
    }
  }
}
```

## Project Structure

```text
03-mcp-server/
├── mcp_server/
│   ├── __init__.py
│   ├── client_demo.py    # End-to-end subprocess MCP client test driver
│   ├── database.py       # SQLite schema, FTS5 search, seeding, analytics
│   ├── protocol.py       # MCP 2024-11-05 JSON-RPC dispatcher & schema validator
│   └── server.py         # stdio transport loop & CLI entry point
├── tests/
│   └── test_mcp_server.py # Unit + live stdio integration tests
├── mcp_config.example.json
├── requirements.txt
└── README.md
```
