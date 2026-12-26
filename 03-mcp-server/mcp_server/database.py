"""SQLite persistence layer with FTS5 full-text search (and LIKE fallback)."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any


class KnowledgeTaskDB:
    """Thread-safe parameterized SQLite store for notes and engineering tasks."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self._fts_enabled = False
        self._init_schema()

    def close(self) -> None:
        self.conn.close()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                tags_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open', 'in_progress', 'done')),
                priority TEXT NOT NULL DEFAULT 'medium'
                    CHECK (priority IN ('low', 'medium', 'high')),
                due_date TEXT,
                note_id INTEGER REFERENCES notes(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        # Enable FTS5 full-text search if compiled into this SQLite build
        try:
            self.conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts
                USING fts5(title, body, tags, content='notes', content_rowid='id');
                """
            )
            self._fts_enabled = True
        except sqlite3.OperationalError:
            self._fts_enabled = False
        self.conn.commit()

    def _sync_fts_insert(self, note_id: int, title: str, body: str, tags: list[str]) -> None:
        if self._fts_enabled:
            self.conn.execute(
                "INSERT INTO notes_fts(rowid, title, body, tags) VALUES (?, ?, ?, ?)",
                (note_id, title, body, " ".join(tags)),
            )

    def _sync_fts_delete(self, row: sqlite3.Row) -> None:
        if self._fts_enabled:
            tags = " ".join(json.loads(row["tags_json"]))
            self.conn.execute(
                "INSERT INTO notes_fts(notes_fts, rowid, title, body, tags) VALUES ('delete', ?, ?, ?, ?)",
                (row["id"], row["title"], row["body"], tags),
            )

    @staticmethod
    def _now_iso() -> str:
        return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _note_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "body": row["body"],
            "tags": json.loads(row["tags_json"]),
            "created_at": row["created_at"],
        }

    @staticmethod
    def _task_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "status": row["status"],
            "priority": row["priority"],
            "due_date": row["due_date"],
            "note_id": row["note_id"],
            "created_at": row["created_at"],
        }

    def create_note(self, title: str, body: str, tags: list[str] | None = None) -> dict[str, Any]:
        clean_tags = sorted({t.strip().lower() for t in (tags or []) if t.strip()})
        now = self._now_iso()
        cur = self.conn.execute(
            "INSERT INTO notes(title, body, tags_json, created_at) VALUES (?, ?, ?, ?)",
            (title.strip(), body.strip(), json.dumps(clean_tags), now),
        )
        note_id = int(cur.lastrowid)
        self._sync_fts_insert(note_id, title.strip(), body.strip(), clean_tags)
        self.conn.commit()
        return self.get_note(note_id)  # type: ignore[return-value]

    def get_note(self, note_id: int) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
        return self._note_row_to_dict(row) if row else None

    def list_notes(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM notes ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [self._note_row_to_dict(r) for r in rows]

    def delete_note(self, note_id: int) -> bool:
        row = self.conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
        if not row:
            return False
        self._sync_fts_delete(row)
        self.conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        self.conn.commit()
        return True

    def search_notes(
        self, query: str, tag: str | None = None, limit: int = 10
    ) -> list[dict[str, Any]]:
        q = query.strip()
        rows: list[sqlite3.Row] = []
        if self._fts_enabled and q:
            # Safe quoted FTS5 tokens to prevent syntax/injection errors
            tokens = [tok.replace('"', "") for tok in q.split() if tok.strip()]
            if tokens:
                match_expr = " OR ".join(f'"{tok}"*' for tok in tokens)
                try:
                    rows = self.conn.execute(
                        """
                        SELECT n.* FROM notes_fts f
                        JOIN notes n ON n.id = f.rowid
                        WHERE notes_fts MATCH ?
                        ORDER BY bm25(notes_fts)
                        LIMIT ?
                        """,
                        (match_expr, limit * 3),
                    ).fetchall()
                except sqlite3.OperationalError:
                    rows = []
        if not rows:
            pattern = f"%{q}%"
            rows = self.conn.execute(
                """
                SELECT * FROM notes
                WHERE title LIKE ? OR body LIKE ? OR tags_json LIKE ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (pattern, pattern, pattern, limit * 3),
            ).fetchall()

        results: list[dict[str, Any]] = []
        tag_filter = tag.strip().lower() if tag else None
        for row in rows:
            note = self._note_row_to_dict(row)
            if tag_filter and tag_filter not in note["tags"]:
                continue
            results.append(note)
            if len(results) >= limit:
                break
        return results

    def create_task(
        self,
        title: str,
        priority: str = "medium",
        due_date: str | None = None,
        note_id: int | None = None,
    ) -> dict[str, Any]:
        if note_id is not None and self.get_note(note_id) is None:
            raise ValueError(f"Referenced note_id={note_id} does not exist.")
        now = self._now_iso()
        cur = self.conn.execute(
            """
            INSERT INTO tasks(title, status, priority, due_date, note_id, created_at)
            VALUES (?, 'open', ?, ?, ?, ?)
            """,
            (title.strip(), priority, due_date, note_id, now),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
        return self._task_row_to_dict(row)

    def list_tasks(
        self, status: str | None = None, priority: str | None = None
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if priority:
            clauses.append("priority = ?")
            params.append(priority)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.conn.execute(
            f"SELECT * FROM tasks {where} ORDER BY id DESC", tuple(params)
        ).fetchall()
        return [self._task_row_to_dict(r) for r in rows]

    def update_task_status(self, task_id: int, status: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise ValueError(f"Task id={task_id} not found.")
        self.conn.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
        self.conn.commit()
        updated = self.conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return self._task_row_to_dict(updated)

    def workspace_summary(self) -> dict[str, Any]:
        notes = self.list_notes(limit=1000)
        tasks = self.list_tasks()
        by_status = Counter(t["status"] for t in tasks)
        by_priority = Counter(t["priority"] for t in tasks if t["status"] != "done")
        tag_counts = Counter(tag for n in notes for tag in n["tags"])
        today = dt.date.today().isoformat()
        overdue = [
            t for t in tasks
            if t["status"] != "done" and t["due_date"] and t["due_date"] < today
        ]
        return {
            "total_notes": len(notes),
            "total_tasks": len(tasks),
            "tasks_by_status": {
                "open": by_status.get("open", 0),
                "in_progress": by_status.get("in_progress", 0),
                "done": by_status.get("done", 0),
            },
            "active_tasks_by_priority": dict(by_priority),
            "overdue_task_count": len(overdue),
            "top_tags": [{"tag": k, "count": v} for k, v in tag_counts.most_common(5)],
            "fts5_enabled": self._fts_enabled,
        }

    def seed_if_empty(self) -> None:
        if self.conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0] > 0:
            return
        n1 = self.create_note(
            "MCP Security Baseline",
            "Validate all tool arguments with strict JSON Schema, use parameterized SQL, "
            "and write diagnostics strictly to stderr on stdio transports.",
            tags=["mcp", "security"],
        )
        n2 = self.create_note(
            "Agent Eval Metrics",
            "Track task completion rate, tool-call F1, citation grounding score, p95 latency, "
            "and pass@k variance across repeated trials.",
            tags=["evaluation", "agents"],
        )
        self.create_note(
            "LangGraph Revision Pattern",
            "Route QA reviewer feedback back to the writer node with a bounded max_revisions "
            "guard to avoid infinite loops.",
            tags=["langgraph", "architecture"],
        )
        self.create_task("Add CI regression gate for citation validity", "high", "2026-12-30", n2["id"])
        self.create_task("Audit MCP server input length caps", "medium", "2027-01-10", n1["id"])
        self.create_task("Document stdio client setup in README", "low", None, None)
