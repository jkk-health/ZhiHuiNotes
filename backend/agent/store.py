"""Agent 自己的切片索引库（独立 SQLite 文件）。

刻意不复用主库：Agent 的索引是可重建的派生数据，放在单独文件里，
既不占主库的“八张核心表”叙事，也避免两个进程同时写 app.db。
"""
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_chunk (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    note_id INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    heading TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL DEFAULT '',
    char_count INTEGER NOT NULL DEFAULT 0,
    content_hash TEXT NOT NULL DEFAULT '',
    embedding BLOB,
    embedding_dim INTEGER,
    embedding_model TEXT,
    note_created_at TEXT NOT NULL DEFAULT '',
    note_updated_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    UNIQUE (note_id, chunk_index)
);
CREATE INDEX IF NOT EXISTS ix_agent_chunk_user ON agent_chunk (user_id);
CREATE INDEX IF NOT EXISTS ix_agent_chunk_note ON agent_chunk (note_id);
"""


class ChunkStore:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            conn.executescript(SCHEMA)
            # 旧索引库补列（不删数据，重建索引时会自动回填）
            columns = {row[1] for row in conn.execute("PRAGMA table_info(agent_chunk)")}
            for name in ("note_created_at", "note_updated_at"):
                if name not in columns:
                    conn.execute(f"ALTER TABLE agent_chunk ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            if self.path != ":memory:":
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA synchronous=NORMAL")
            yield conn
            conn.commit()
        finally:
            conn.close()

    # ------------------------------------------------------------ 写入 --

    def replace_note(
        self,
        user_id: int,
        note_id: int,
        title: str,
        chunks: list[dict],
        *,
        created_at: str = "",
        updated_at: str = "",
    ) -> None:
        """整体替换一篇笔记的切片；chunks 需含 text/heading/hash/embedding/dim/model。"""
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as conn:
            keep = set()
            for index, chunk in enumerate(chunks):
                keep.add(index)
                conn.execute(
                    """
                    INSERT INTO agent_chunk
                        (user_id, note_id, chunk_index, title, heading, text, char_count,
                         content_hash, embedding, embedding_dim, embedding_model,
                         note_created_at, note_updated_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(note_id, chunk_index) DO UPDATE SET
                        user_id=excluded.user_id, title=excluded.title, heading=excluded.heading,
                        text=excluded.text, char_count=excluded.char_count,
                        content_hash=excluded.content_hash, embedding=excluded.embedding,
                        embedding_dim=excluded.embedding_dim, embedding_model=excluded.embedding_model,
                        note_created_at=excluded.note_created_at,
                        note_updated_at=excluded.note_updated_at,
                        updated_at=excluded.updated_at
                    """,
                    (
                        user_id,
                        note_id,
                        index,
                        title[:200],
                        (chunk.get("heading") or "")[:200],
                        chunk.get("text") or "",
                        len(chunk.get("text") or ""),
                        chunk.get("hash") or "",
                        chunk.get("embedding"),
                        chunk.get("dim"),
                        chunk.get("model"),
                        (created_at or "")[:40],
                        (updated_at or "")[:40],
                        now,
                    ),
                )
            if not keep:
                conn.execute("DELETE FROM agent_chunk WHERE note_id=?", (note_id,))
                return
            placeholders = ",".join("?" for _ in keep)
            conn.execute(
                f"DELETE FROM agent_chunk WHERE note_id=? AND chunk_index NOT IN ({placeholders})",
                (note_id, *sorted(keep)),
            )

    def delete_note(self, note_id: int) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM agent_chunk WHERE note_id=?", (note_id,))

    def delete_missing(self, user_id: int, keep_note_ids: set[int]) -> None:
        with self._conn() as conn:
            if not keep_note_ids:
                conn.execute("DELETE FROM agent_chunk WHERE user_id=?", (user_id,))
                return
            placeholders = ",".join("?" for _ in keep_note_ids)
            conn.execute(
                f"DELETE FROM agent_chunk WHERE user_id=? AND note_id NOT IN ({placeholders})",
                (user_id, *sorted(keep_note_ids)),
            )

    # ------------------------------------------------------------ 读取 --

    def existing(self, note_id: int) -> dict[int, dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM agent_chunk WHERE note_id=?", (note_id,)).fetchall()
        return {row["chunk_index"]: dict(row) for row in rows}

    def rows(self, user_id: int, note_id: int | None = None) -> list[dict]:
        sql = "SELECT * FROM agent_chunk WHERE user_id=?"
        args: list = [user_id]
        if note_id is not None:
            sql += " AND note_id=?"
            args.append(note_id)
        with self._conn() as conn:
            rows = conn.execute(sql, args).fetchall()
        return [dict(row) for row in rows]

    def recent_rows(self, user_id: int, since: str) -> list[dict]:
        """按笔记更新时间取某个时间点之后的切片（用于“今天/最近学了什么”）。"""
        with self._conn() as conn:
            rows = conn.execute(
                """SELECT * FROM agent_chunk
                   WHERE user_id=? AND note_updated_at >= ?
                   ORDER BY note_updated_at DESC, note_id DESC, chunk_index ASC""",
                (user_id, since),
            ).fetchall()
        return [dict(row) for row in rows]

    def counts(self, user_id: int) -> dict:
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS chunks,
                       COUNT(DISTINCT note_id) AS notes,
                       SUM(CASE WHEN embedding IS NOT NULL THEN 1 ELSE 0 END) AS embedded,
                       MAX(updated_at) AS updated_at
                FROM agent_chunk WHERE user_id=?
                """,
                (user_id,),
            ).fetchone()
        return {
            "notes": row["notes"] or 0,
            "chunks": row["chunks"] or 0,
            "embedded": row["embedded"] or 0,
            "updated_at": row["updated_at"],
        }

    def clear_user(self, user_id: int) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM agent_chunk WHERE user_id=?", (user_id,))
