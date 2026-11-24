"""Agent 记忆持久层：会话、消息和长期记忆。

仍然放在 Agent 自己的 SQLite 文件里，不碰主库；索引可以重建，
记忆不会随索引重建丢失（只清 agent_chunk 表）。
"""
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_conversation (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    summary_upto INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_agent_conv_user ON agent_conversation (user_id, updated_at);

CREATE TABLE IF NOT EXISTS agent_message (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT '',
    sources TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_agent_msg_conv ON agent_message (conversation_id, id);

CREATE TABLE IF NOT EXISTS agent_memory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (user_id, content)
);
CREATE INDEX IF NOT EXISTS ix_agent_memory_user ON agent_memory (user_id);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class MemoryStore:
    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            yield conn
            conn.commit()
        finally:
            conn.close()

    # ---------------------------------------------------------- 会话 --

    def create_conversation(self, user_id: int, title: str = "") -> dict:
        now = _now()
        with self._conn() as conn:
            cursor = conn.execute(
                "INSERT INTO agent_conversation (user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (user_id, (title or "")[:60], now, now),
            )
            conversation_id = cursor.lastrowid
        return self.get_conversation(user_id, conversation_id)

    def get_conversation(self, user_id: int, conversation_id: int) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM agent_conversation WHERE id=? AND user_id=?",
                (conversation_id, user_id),
            ).fetchone()
        return dict(row) if row else None

    def latest_conversation(self, user_id: int) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM agent_conversation WHERE user_id=? ORDER BY updated_at DESC, id DESC LIMIT 1",
                (user_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_conversations(self, user_id: int, limit: int = 30) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT c.*,
                       (SELECT COUNT(*) FROM agent_message m WHERE m.conversation_id=c.id) AS message_count,
                       (SELECT m.content FROM agent_message m
                        WHERE m.conversation_id=c.id AND m.role='user'
                        ORDER BY m.id DESC LIMIT 1) AS preview
                FROM agent_conversation c
                WHERE c.user_id=?
                ORDER BY c.updated_at DESC, c.id DESC
                LIMIT ?
                """,
                (user_id, max(1, min(limit, 100))),
            ).fetchall()
        return [dict(row) for row in rows]

    def delete_conversation(self, user_id: int, conversation_id: int) -> bool:
        with self._conn() as conn:
            owned = conn.execute(
                "SELECT 1 FROM agent_conversation WHERE id=? AND user_id=?",
                (conversation_id, user_id),
            ).fetchone()
            if not owned:
                return False
            conn.execute("DELETE FROM agent_message WHERE conversation_id=?", (conversation_id,))
            conn.execute(
                "DELETE FROM agent_conversation WHERE id=? AND user_id=?",
                (conversation_id, user_id),
            )
        return True

    def add_message(
        self,
        conversation_id: int,
        user_id: int,
        role: str,
        content: str,
        *,
        mode: str = "",
        sources: str = "",
    ) -> int:
        now = _now()
        with self._conn() as conn:
            owned = conn.execute(
                "SELECT title FROM agent_conversation WHERE id=? AND user_id=?",
                (conversation_id, user_id),
            ).fetchone()
            if not owned:
                raise ValueError("会话不存在")
            cursor = conn.execute(
                """INSERT INTO agent_message
                   (conversation_id, user_id, role, content, mode, sources, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (conversation_id, user_id, role, content, mode, sources, now),
            )
            title = owned["title"]
            if role == "user" and not title:
                title = content.strip().replace("\n", " ")[:30]
            conn.execute(
                "UPDATE agent_conversation SET title=?, updated_at=? WHERE id=?",
                (title, now, conversation_id),
            )
            return cursor.lastrowid

    def messages(
        self, conversation_id: int, user_id: int, *, limit: int = 50, after_id: int = 0
    ) -> list[dict]:
        with self._conn() as conn:
            owned = conn.execute(
                "SELECT 1 FROM agent_conversation WHERE id=? AND user_id=?",
                (conversation_id, user_id),
            ).fetchone()
            if not owned:
                return []
            rows = conn.execute(
                """SELECT * FROM agent_message
                   WHERE conversation_id=? AND id>?
                   ORDER BY id ASC LIMIT ?""",
                (conversation_id, after_id, max(1, min(limit, 200))),
            ).fetchall()
        return [dict(row) for row in rows]

    def count_messages(self, conversation_id: int, user_id: int) -> int:
        with self._conn() as conn:
            row = conn.execute(
                """SELECT COUNT(*) AS total FROM agent_message
                   WHERE conversation_id=? AND user_id=?""",
                (conversation_id, user_id),
            ).fetchone()
        return row["total"] if row else 0

    def update_summary(self, conversation_id: int, user_id: int, summary: str, upto: int) -> None:
        with self._conn() as conn:
            conn.execute(
                """UPDATE agent_conversation SET summary=?, summary_upto=?, updated_at=?
                   WHERE id=? AND user_id=?""",
                (summary[:1200], int(upto), _now(), conversation_id, user_id),
            )

    # ---------------------------------------------------------- 长期记忆 --

    def memories(self, user_id: int) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_memory WHERE user_id=? ORDER BY id DESC", (user_id,)
            ).fetchall()
        return [dict(row) for row in rows]

    def add_memory(self, user_id: int, content: str) -> dict | None:
        content = (content or "").strip()[:200]
        if not content:
            return None
        with self._conn() as conn:
            try:
                cursor = conn.execute(
                    "INSERT INTO agent_memory (user_id, content, created_at) VALUES (?, ?, ?)",
                    (user_id, content, _now()),
                )
                memory_id = cursor.lastrowid
            except sqlite3.IntegrityError:
                row = conn.execute(
                    "SELECT * FROM agent_memory WHERE user_id=? AND content=?",
                    (user_id, content),
                ).fetchone()
                return dict(row) if row else None
        return {"id": memory_id, "user_id": user_id, "content": content}

    def delete_memory(self, user_id: int, memory_id: int) -> bool:
        with self._conn() as conn:
            cursor = conn.execute(
                "DELETE FROM agent_memory WHERE id=? AND user_id=?", (memory_id, user_id)
            )
        return cursor.rowcount > 0

    def forget(self, user_id: int, keyword: str) -> int:
        keyword = (keyword or "").strip()
        if not keyword:
            return 0
        with self._conn() as conn:
            cursor = conn.execute(
                "DELETE FROM agent_memory WHERE user_id=? AND content LIKE ?",
                (user_id, f"%{keyword}%"),
            )
        return cursor.rowcount
