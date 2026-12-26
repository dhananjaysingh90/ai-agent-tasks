"""stdio transport loop for the Knowledge & Tasks MCP Server."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .database import KnowledgeTaskDB
from .protocol import MCPDispatcher


def serve_stdio(db_path: str | Path = ":memory:", seed: bool = False) -> int:
    db = KnowledgeTaskDB(db_path)
    if seed:
        db.seed_if_empty()
    dispatcher = MCPDispatcher(db)
    print(f"[knowledge-tasks-mcp] ready (db={db_path})", file=sys.stderr, flush=True)

    try:
        for line in sys.stdin:
            stripped = line.strip()
            if not stripped:
                continue
            response = dispatcher.handle_raw_line(stripped)
            if response is not None:
                sys.stdout.write(json.dumps(response) + "\n")
                sys.stdout.flush()
    finally:
        db.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="knowledge-tasks-mcp",
        description="Run the Knowledge Base & Task Tracker MCP server over stdio.",
    )
    parser.add_argument(
        "--db",
        default="workspace.db",
        help="Path to SQLite database file or ':memory:' (default: workspace.db).",
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Seed sample notes and tasks if the database is empty.",
    )
    args = parser.parse_args(argv)
    return serve_stdio(db_path=args.db, seed=args.seed)


if __name__ == "__main__":
    raise SystemExit(main())
