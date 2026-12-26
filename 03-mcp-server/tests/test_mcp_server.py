"""Unit and live stdio subprocess integration tests for the MCP server."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

from mcp_server.database import KnowledgeTaskDB
from mcp_server.protocol import (
    INVALID_PARAMS,
    METHOD_NOT_FOUND,
    PARSE_ERROR,
    MCPDispatcher,
)


class TestMCPServer(unittest.TestCase):
    def setUp(self) -> None:
        self.db = KnowledgeTaskDB(":memory:")
        self.db.seed_if_empty()
        self.dispatcher = MCPDispatcher(self.db)

    def tearDown(self) -> None:
        self.db.close()

    def test_initialize_and_capabilities(self) -> None:
        resp = self.dispatcher.handle_message(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
        )
        assert resp is not None
        self.assertEqual(resp["result"]["protocolVersion"], "2024-11-05")
        self.assertIn("tools", resp["result"]["capabilities"])
        self.assertIn("resources", resp["result"]["capabilities"])
        self.assertIn("prompts", resp["result"]["capabilities"])

    def test_notification_returns_none(self) -> None:
        resp = self.dispatcher.handle_message(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}
        )
        self.assertIsNone(resp)

    def test_note_crud_and_search(self) -> None:
        created = self.dispatcher.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "kb_create_note",
                    "arguments": {
                        "title": "Prompt Injection Defense",
                        "body": "Always isolate untrusted tool outputs from instructions.",
                        "tags": ["security", "agents"],
                    },
                },
            }
        )
        assert created is not None
        note = json.loads(created["result"]["content"][0]["text"])
        self.assertEqual(note["title"], "Prompt Injection Defense")

        found = self.dispatcher.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "kb_search_notes",
                    "arguments": {"query": "injection", "tag": "security"},
                },
            }
        )
        assert found is not None
        matches = json.loads(found["result"]["content"][0]["text"])
        self.assertTrue(any(m["id"] == note["id"] for m in matches))

        deleted = self.dispatcher.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "kb_delete_note", "arguments": {"note_id": note["id"]}},
            }
        )
        assert deleted is not None
        self.assertTrue(json.loads(deleted["result"]["content"][0]["text"])["deleted"])

    def test_sql_injection_is_neutralized(self) -> None:
        evil = "'; DROP TABLE notes; --"
        hits = self.db.search_notes(evil)
        self.assertEqual(hits, [])
        self.assertGreaterEqual(len(self.db.list_notes()), 3)

    def test_jsonrpc_error_codes(self) -> None:
        parse_err = self.dispatcher.handle_raw_line("{not json")
        assert parse_err is not None
        self.assertEqual(parse_err["error"]["code"], PARSE_ERROR)

        method_err = self.dispatcher.handle_message(
            {"jsonrpc": "2.0", "id": 5, "method": "does/not_exist"}
        )
        assert method_err is not None
        self.assertEqual(method_err["error"]["code"], METHOD_NOT_FOUND)

        param_err = self.dispatcher.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "task_create", "arguments": {"priority": "urgent"}},
            }
        )
        assert param_err is not None
        self.assertEqual(param_err["error"]["code"], INVALID_PARAMS)

    def test_resources_and_prompts(self) -> None:
        res = self.dispatcher.handle_message(
            {"jsonrpc": "2.0", "id": 7, "method": "resources/read", "params": {"uri": "kb://notes/1"}}
        )
        assert res is not None
        note = json.loads(res["result"]["contents"][0]["text"])
        self.assertEqual(note["id"], 1)

        prompt = self.dispatcher.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 8,
                "method": "prompts/get",
                "params": {"name": "summarize_topic", "arguments": {"topic": "MCP"}},
            }
        )
        assert prompt is not None
        self.assertIn("MCP", prompt["result"]["messages"][0]["content"]["text"])

    def test_live_stdio_subprocess_roundtrip(self) -> None:
        root = Path(__file__).resolve().parent.parent
        proc = subprocess.Popen(
            [sys.executable, "-m", "mcp_server.server", "--db", ":memory:", "--seed"],
            cwd=str(root),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        try:
            assert proc.stdin and proc.stdout
            requests = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "id": 2, "method": "ping"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
            ]
            for req in requests:
                proc.stdin.write(json.dumps(req) + "\n")
                proc.stdin.flush()
                resp = json.loads(proc.stdout.readline())
                self.assertEqual(resp["id"], req["id"])
                self.assertIn("result", resp)
        finally:
            if proc.stdin:
                proc.stdin.close()
            proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
