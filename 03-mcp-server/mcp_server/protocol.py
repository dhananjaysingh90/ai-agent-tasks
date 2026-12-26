"""MCP 2024-11-05 JSON-RPC 2.0 protocol dispatcher with schema validation."""

from __future__ import annotations

import json
import re
from typing import Any, Callable

from .database import KnowledgeTaskDB

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "knowledge-tasks-mcp", "version": "1.0.0"}

# Standard JSON-RPC 2.0 error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603


class ProtocolError(Exception):
    """Structured JSON-RPC error."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "kb_create_note",
        "description": "Create a persistent knowledge-base note with optional tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "minLength": 1, "maxLength": 200},
                "body": {"type": "string", "minLength": 1, "maxLength": 10000},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "body"],
            "additionalProperties": False,
        },
    },
    {
        "name": "kb_search_notes",
        "description": "Search notes using ranked full-text search (FTS5 when available).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 300},
                "tag": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "kb_get_note",
        "description": "Fetch a single note by numeric ID.",
        "inputSchema": {
            "type": "object",
            "properties": {"note_id": {"type": "integer", "minimum": 1}},
            "required": ["note_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "kb_delete_note",
        "description": "Delete a note by ID.",
        "inputSchema": {
            "type": "object",
            "properties": {"note_id": {"type": "integer", "minimum": 1}},
            "required": ["note_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "task_create",
        "description": "Create a tracked engineering task optionally linked to a note.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "minLength": 1, "maxLength": 200},
                "priority": {"type": "string", "enum": ["low", "medium", "high"]},
                "due_date": {"type": "string"},
                "note_id": {"type": "integer", "minimum": 1},
            },
            "required": ["title"],
            "additionalProperties": False,
        },
    },
    {
        "name": "task_list",
        "description": "List tasks filtered by status and/or priority.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["open", "in_progress", "done"]},
                "priority": {"type": "string", "enum": ["low", "medium", "high"]},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "task_update_status",
        "description": "Update an existing task's status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "integer", "minimum": 1},
                "status": {"type": "string", "enum": ["open", "in_progress", "done"]},
            },
            "required": ["task_id", "status"],
            "additionalProperties": False,
        },
    },
    {
        "name": "workspace_summary",
        "description": "Return note/task counts, top tags, and overdue task analytics.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]

RESOURCES: list[dict[str, Any]] = [
    {
        "uri": "kb://notes/index",
        "name": "Notes Index",
        "description": "JSON list of all knowledge-base notes.",
        "mimeType": "application/json",
    },
    {
        "uri": "kb://tasks/open",
        "name": "Open Tasks",
        "description": "JSON list of open and in-progress tasks.",
        "mimeType": "application/json",
    },
    {
        "uri": "kb://stats/overview",
        "name": "Workspace Overview",
        "description": "Summary metrics across notes and tasks.",
        "mimeType": "application/json",
    },
]

RESOURCE_TEMPLATES: list[dict[str, Any]] = [
    {
        "uriTemplate": "kb://notes/{id}",
        "name": "Single Note",
        "description": "Read a specific knowledge-base note by ID.",
        "mimeType": "application/json",
    }
]

PROMPTS: list[dict[str, Any]] = [
    {
        "name": "daily_standup",
        "description": "Generate a focused daily standup prompt grounded in live tasks.",
        "arguments": [],
    },
    {
        "name": "summarize_topic",
        "description": "Retrieve relevant notes for a topic and build a synthesis prompt.",
        "arguments": [{"name": "topic", "description": "Topic keyword to search", "required": True}],
    },
]


def _validate_args(schema: dict[str, Any], args: Any) -> dict[str, Any]:
    if not isinstance(args, dict):
        raise ProtocolError(INVALID_PARAMS, "Tool arguments must be a JSON object.")
    props = schema.get("properties", {})
    for req in schema.get("required", []):
        if req not in args:
            raise ProtocolError(INVALID_PARAMS, f"Missing required argument: {req!r}")
    if schema.get("additionalProperties") is False:
        unknown = set(args.keys()) - set(props.keys())
        if unknown:
            raise ProtocolError(INVALID_PARAMS, f"Unexpected argument(s): {sorted(unknown)}")

    for key, val in args.items():
        spec = props.get(key, {})
        expected = spec.get("type")
        if expected == "string":
            if not isinstance(val, str):
                raise ProtocolError(INVALID_PARAMS, f"{key!r} must be a string.")
            if len(val) < spec.get("minLength", 0):
                raise ProtocolError(INVALID_PARAMS, f"{key!r} is too short.")
            if "maxLength" in spec and len(val) > spec["maxLength"]:
                raise ProtocolError(INVALID_PARAMS, f"{key!r} exceeds max length {spec['maxLength']}.")
        elif expected == "integer":
            if isinstance(val, bool) or not isinstance(val, int):
                raise ProtocolError(INVALID_PARAMS, f"{key!r} must be an integer.")
            if "minimum" in spec and val < spec["minimum"]:
                raise ProtocolError(INVALID_PARAMS, f"{key!r} must be >= {spec['minimum']}.")
            if "maximum" in spec and val > spec["maximum"]:
                raise ProtocolError(INVALID_PARAMS, f"{key!r} must be <= {spec['maximum']}.")
        elif expected == "array":
            if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
                raise ProtocolError(INVALID_PARAMS, f"{key!r} must be an array of strings.")
        if "enum" in spec and val not in spec["enum"]:
            raise ProtocolError(INVALID_PARAMS, f"{key!r} must be one of {spec['enum']}.")
    return args


class MCPDispatcher:
    """Routes MCP JSON-RPC 2.0 requests to SQLite-backed tools, resources, and prompts."""

    def __init__(self, db: KnowledgeTaskDB) -> None:
        self.db = db
        self._tool_schemas = {t["name"]: t["inputSchema"] for t in TOOL_DEFINITIONS}
        self._tool_handlers: dict[str, Callable[[dict[str, Any]], Any]] = {
            "kb_create_note": lambda a: self.db.create_note(
                a["title"], a["body"], a.get("tags")
            ),
            "kb_search_notes": lambda a: self.db.search_notes(
                a["query"], a.get("tag"), a.get("limit", 10)
            ),
            "kb_get_note": lambda a: self._require_note(a["note_id"]),
            "kb_delete_note": lambda a: {"deleted": self.db.delete_note(a["note_id"])},
            "task_create": lambda a: self.db.create_task(
                a["title"], a.get("priority", "medium"), a.get("due_date"), a.get("note_id")
            ),
            "task_list": lambda a: self.db.list_tasks(a.get("status"), a.get("priority")),
            "task_update_status": lambda a: self.db.update_task_status(
                a["task_id"], a["status"]
            ),
            "workspace_summary": lambda _: self.db.workspace_summary(),
        }

    def _require_note(self, note_id: int) -> dict[str, Any]:
        note = self.db.get_note(note_id)
        if not note:
            raise ValueError(f"Note id={note_id} not found.")
        return note

    @staticmethod
    def _error_response(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
        err: dict[str, Any] = {"code": code, "message": message}
        if data is not None:
            err["data"] = data
        return {"jsonrpc": "2.0", "id": req_id, "error": err}

    def handle_raw_line(self, raw_line: str) -> dict[str, Any] | None:
        """Parse one JSON-RPC line and return a response dict (None for notifications)."""
        try:
            msg = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            return self._error_response(None, PARSE_ERROR, f"Parse error: {exc.msg}")
        return self.handle_message(msg)

    def handle_message(self, msg: Any) -> dict[str, Any] | None:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or "method" not in msg:
            return self._error_response(
                msg.get("id") if isinstance(msg, dict) else None,
                INVALID_REQUEST,
                "Invalid JSON-RPC 2.0 request.",
            )

        method = msg["method"]
        params = msg.get("params") or {}
        is_notification = "id" not in msg
        req_id = msg.get("id")

        if is_notification:
            # e.g., notifications/initialized, notifications/cancelled
            return None

        try:
            result = self._dispatch(method, params)
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except ProtocolError as exc:
            return self._error_response(req_id, exc.code, exc.message, exc.data)
        except Exception as exc:
            return self._error_response(req_id, INTERNAL_ERROR, f"{type(exc).__name__}: {exc}")

    def _dispatch(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if method == "initialize":
            return {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                    "prompts": {"listChanged": False},
                },
                "serverInfo": SERVER_INFO,
            }
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOL_DEFINITIONS}
        if method == "tools/call":
            return self._call_tool(params)
        if method == "resources/list":
            return {"resources": RESOURCES}
        if method == "resources/templates/list":
            return {"resourceTemplates": RESOURCE_TEMPLATES}
        if method == "resources/read":
            return self._read_resource(params)
        if method == "prompts/list":
            return {"prompts": PROMPTS}
        if method == "prompts/get":
            return self._get_prompt(params)
        raise ProtocolError(METHOD_NOT_FOUND, f"Unknown method: {method!r}")

    def _call_tool(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        if name not in self._tool_handlers:
            raise ProtocolError(INVALID_PARAMS, f"Unknown tool: {name!r}")
        args = _validate_args(self._tool_schemas[name], params.get("arguments", {}))
        try:
            output = self._tool_handlers[name](args)
            return {
                "content": [{"type": "text", "text": json.dumps(output, indent=2)}],
                "isError": False,
            }
        except ValueError as exc:
            return {
                "content": [{"type": "text", "text": str(exc)}],
                "isError": True,
            }

    def _read_resource(self, params: dict[str, Any]) -> dict[str, Any]:
        uri = params.get("uri", "")
        if uri == "kb://notes/index":
            data = self.db.list_notes(limit=200)
        elif uri == "kb://tasks/open":
            data = [t for t in self.db.list_tasks() if t["status"] != "done"]
        elif uri == "kb://stats/overview":
            data = self.db.workspace_summary()
        else:
            match = re.fullmatch(r"kb://notes/(\d+)", uri)
            if not match:
                raise ProtocolError(INVALID_PARAMS, f"Unknown resource URI: {uri!r}")
            note = self.db.get_note(int(match.group(1)))
            if not note:
                raise ProtocolError(INVALID_PARAMS, f"Note resource not found: {uri!r}")
            data = note
        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "application/json",
                    "text": json.dumps(data, indent=2),
                }
            ]
        }

    def _get_prompt(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "daily_standup":
            tasks = self.db.list_tasks()
            active = [t for t in tasks if t["status"] != "done"]
            text = (
                "Write a concise daily engineering standup update using these active tasks:\n"
                + json.dumps(active, indent=2)
            )
            return {
                "description": "Standup grounded in current workspace tasks.",
                "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
            }
        if name == "summarize_topic":
            topic = str(args.get("topic", "")).strip()
            if not topic:
                raise ProtocolError(INVALID_PARAMS, "Prompt 'summarize_topic' requires 'topic'.")
            notes = self.db.search_notes(topic, limit=5)
            text = (
                f"Summarize what our knowledge base says about '{topic}'. Cite note IDs:\n"
                + json.dumps(notes, indent=2)
            )
            return {
                "description": f"Synthesis prompt for topic '{topic}'.",
                "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
            }
        raise ProtocolError(INVALID_PARAMS, f"Unknown prompt: {name!r}")
