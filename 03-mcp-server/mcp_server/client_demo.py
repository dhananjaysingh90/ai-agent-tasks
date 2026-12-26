"""Live subprocess demo client speaking MCP JSON-RPC 2.0 over stdio."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _rpc(proc: subprocess.Popen[str], req_id: int, method: str, params: dict | None = None) -> dict:
    payload = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params is not None:
        payload["params"] = params
    assert proc.stdin and proc.stdout
    proc.stdin.write(json.dumps(payload) + "\n")
    proc.stdin.flush()
    line = proc.stdout.readline()
    return json.loads(line)


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent
    proc = subprocess.Popen(
        [sys.executable, "-m", "mcp_server.server", "--db", ":memory:", "--seed"],
        cwd=str(project_root),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        init = _rpc(proc, 1, "initialize", {"protocolVersion": "2024-11-05"})
        print("1. initialize ->", json.dumps(init["result"]["serverInfo"]))

        assert proc.stdin
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        proc.stdin.flush()

        tools = _rpc(proc, 2, "tools/list")
        names = [t["name"] for t in tools["result"]["tools"]]
        print(f"2. tools/list -> {len(names)} tools:", ", ".join(names))

        search = _rpc(proc, 3, "tools/call", {"name": "kb_search_notes", "arguments": {"query": "security"}})
        print("3. tools/call(kb_search_notes) ->", search["result"]["content"][0]["text"])

        created = _rpc(
            proc,
            4,
            "tools/call",
            {
                "name": "task_create",
                "arguments": {"title": "Ship MCP server to production", "priority": "high"},
            },
        )
        print("4. tools/call(task_create) ->", created["result"]["content"][0]["text"])

        res = _rpc(proc, 5, "resources/read", {"uri": "kb://stats/overview"})
        print("5. resources/read(kb://stats/overview) ->", res["result"]["contents"][0]["text"])

        prompt = _rpc(proc, 6, "prompts/get", {"name": "daily_standup"})
        print("6. prompts/get(daily_standup) ->", prompt["result"]["description"])
    finally:
        if proc.stdin:
            proc.stdin.close()
        proc.wait(timeout=5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
