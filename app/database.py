from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import aiosqlite


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """Асинхронное хранилище данных бота на SQLite (aiosqlite)."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    async def init(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.db_path) as conn:
            await conn.executescript(
                """
                PRAGMA journal_mode = WAL;
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    full_name TEXT NOT NULL DEFAULT '',
                    timezone TEXT NOT NULL DEFAULT 'Europe/Warsaw',
                    city TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    is_done INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_tasks_user ON tasks(user_id, is_done);

                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_notes_user ON notes(user_id);

                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    remind_at TEXT NOT NULL,
                    repeat_daily INTEGER NOT NULL DEFAULT 0,
                    daily_time TEXT,
                    is_sent INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_reminders_due
                    ON reminders(is_sent, remind_at);
                """
            )
            await conn.commit()

    # ---------- Users ----------

    async def ensure_user(
        self,
        user_id: int,
        full_name: str,
        default_timezone: str,
    ) -> None:
        async with aiosqlite.connect(self.db_path) as conn:
            await conn.execute(
                """
                INSERT INTO users (user_id, full_name, timezone, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET full_name = excluded.full_name
                """,
                (user_id, full_name, default_timezone, _utc_now_iso()),
            )
            await conn.commit()

    async def get_user_timezone(self, user_id: int, fallback: str) -> str:
        async with aiosqlite.connect(self.db_path) as conn:
            cursor = await conn.execute(
                "SELECT timezone FROM users WHERE user_id = ?",
                (user_id,),
            )
            row = await cursor.fetchone()
            return row[0] if row and row[0] else fallback

    async def set_user_timezone(self, user_id: int, tz_name: str) -> None:
        async with aiosqlite.connect(self.db_path) as conn:
            await conn.execute(
                "UPDATE users SET timezone = ? WHERE user_id = ?",
                (tz_name, user_id),
            )
            await conn.commit()

    async def get_user_city(self, user_id: int) -> str | None:
        async with aiosqlite.connect(self.db_path) as conn:
            cursor = await conn.execute(
                "SELECT city FROM users WHERE user_id = ?",
                (user_id,),
            )
            row = await cursor.fetchone()
            return row[0] if row and row[0] else None

    async def set_user_city(self, user_id: int, city: str) -> None:
        async with aiosqlite.connect(self.db_path) as conn:
            await conn.execute(
                "UPDATE users SET city = ? WHERE user_id = ?",
                (city, user_id),
            )
            await conn.commit()

    async def get_dashboard_counts(self, user_id: int) -> dict[str, int]:
        async with aiosqlite.connect(self.db_path) as conn:
            cur = await conn.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM tasks WHERE user_id = ? AND is_done = 0),
                    (SELECT COUNT(*) FROM tasks WHERE user_id = ? AND is_done = 1),
                    (SELECT COUNT(*) FROM notes WHERE user_id = ?),
                    (SELECT COUNT(*) FROM reminders WHERE user_id = ? AND is_sent = 0)
                """,
                (user_id, user_id, user_id, user_id),
            )
            row = await cur.fetchone()
            if not row:
                return {"active_tasks": 0, "done_tasks": 0, "notes": 0, "active_reminders": 0}
            return {
                "active_tasks": row[0],
                "done_tasks": row[1],
                "notes": row[2],
                "active_reminders": row[3],
            }

    # ---------- Tasks ----------

    async def add_task(self, user_id: int, title: str) -> int:
        async with aiosqlite.connect(self.db_path) as conn:
            cur = await conn.execute(
                "INSERT INTO tasks (user_id, title, created_at) VALUES (?, ?, ?)",
                (user_id, title.strip(), _utc_now_iso()),
            )
            await conn.commit()
            return int(cur.lastrowid)

    async def list_tasks(self, user_id: int) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as conn:
            conn.row_factory = aiosqlite.Row
            cur = await conn.execute(
                """
                SELECT id, title, is_done, created_at
                FROM tasks
                WHERE user_id = ?
                ORDER BY is_done ASC, id DESC
                LIMIT 30
                """,
                (user_id,),
            )
            rows = await cur.fetchall()
            return [dict(r) for r in rows]

    async def toggle_task(self, user_id: int, task_id: int) -> bool:
        async with aiosqlite.connect(self.db_path) as conn:
            cur = await conn.execute(
                """
                UPDATE tasks
                SET is_done = CASE WHEN is_done = 0 THEN 1 ELSE 0 END
                WHERE id = ? AND user_id = ?
                """,
                (task_id, user_id),
            )
            await conn.commit()
            return cur.rowcount > 0

    async def delete_task(self, user_id: int, task_id: int) -> bool:
        async with aiosqlite.connect(self.db_path) as conn:
            cur = await conn.execute(
                "DELETE FROM tasks WHERE id = ? AND user_id = ?",
                (task_id, user_id),
            )
            await conn.commit()
            return cur.rowcount > 0

    async def clear_done_tasks(self, user_id: int) -> int:
        async with aiosqlite.connect(self.db_path) as conn:
            cur = await conn.execute(
                "DELETE FROM tasks WHERE user_id = ? AND is_done = 1",
                (user_id,),
            )
            await conn.commit()
            return cur.rowcount

    # ---------- Notes ----------

    async def add_note(self, user_id: int, title: str, content: str) -> int:
        async with aiosqlite.connect(self.db_path) as conn:
            cur = await conn.execute(
                "INSERT INTO notes (user_id, title, content, created_at) VALUES (?, ?, ?, ?)",
                (user_id, title.strip(), content.strip(), _utc_now_iso()),
            )
            await conn.commit()
            return int(cur.lastrowid)

    async def list_notes(
        self,
        user_id: int,
        query: str | None = None,
    ) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as conn:
            conn.row_factory = aiosqlite.Row
            if query:
                pattern = f"%{query.strip()}%"
                cur = await conn.execute(
                    """
                    SELECT id, title, content, created_at
                    FROM notes
                    WHERE user_id = ? AND (title LIKE ? OR content LIKE ?)
                    ORDER BY id DESC
                    LIMIT 25
                    """,
                    (user_id, pattern, pattern),
                )
            else:
                cur = await conn.execute(
                    """
                    SELECT id, title, content, created_at
                    FROM notes
                    WHERE user_id = ?
                    ORDER BY id DESC
                    LIMIT 25
                    """,
                    (user_id,),
                )
            rows = await cur.fetchall()
            return [dict(r) for r in rows]

    async def get_note(self, user_id: int, note_id: int) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.db_path) as conn:
            conn.row_factory = aiosqlite.Row
            cur = await conn.execute(
                "SELECT id, title, content, created_at FROM notes WHERE id = ? AND user_id = ?",
                (note_id, user_id),
            )
            row = await cur.fetchone()
            return dict(row) if row else None

    async def delete_note(self, user_id: int, note_id: int) -> bool:
        async with aiosqlite.connect(self.db_path) as conn:
            cur = await conn.execute(
                "DELETE FROM notes WHERE id = ? AND user_id = ?",
                (note_id, user_id),
            )
            await conn.commit()
            return cur.rowcount > 0

    # ---------- Reminders ----------

    async def add_reminder(
        self,
        user_id: int,
        text: str,
        remind_at_utc_iso: str,
        repeat_daily: bool = False,
        daily_time: str | None = None,
    ) -> int:
        async with aiosqlite.connect(self.db_path) as conn:
            cur = await conn.execute(
                """
                INSERT INTO reminders
                    (user_id, text, remind_at, repeat_daily, daily_time, is_sent, created_at)
                VALUES (?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    user_id,
                    text.strip(),
                    remind_at_utc_iso,
                    1 if repeat_daily else 0,
                    daily_time,
                    _utc_now_iso(),
                ),
            )
            await conn.commit()
            return int(cur.lastrowid)

    async def list_reminders(self, user_id: int) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as conn:
            conn.row_factory = aiosqlite.Row
            cur = await conn.execute(
                """
                SELECT id, text, remind_at, repeat_daily, daily_time
                FROM reminders
                WHERE user_id = ? AND is_sent = 0
                ORDER BY remind_at ASC
                LIMIT 25
                """,
                (user_id,),
            )
            rows = await cur.fetchall()
            return [dict(r) for r in rows]

    async def delete_reminder(self, user_id: int, reminder_id: int) -> bool:
        async with aiosqlite.connect(self.db_path) as conn:
            cur = await conn.execute(
                "DELETE FROM reminders WHERE id = ? AND user_id = ?",
                (reminder_id, user_id),
            )
            await conn.commit()
            return cur.rowcount > 0

    async def get_due_reminders(self, now_utc_iso: str) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as conn:
            conn.row_factory = aiosqlite.Row
            cur = await conn.execute(
                """
                SELECT r.id, r.user_id, r.text, r.remind_at, r.repeat_daily, r.daily_time,
                       u.timezone
                FROM reminders r
                LEFT JOIN users u ON u.user_id = r.user_id
                WHERE r.is_sent = 0 AND r.remind_at <= ?
                ORDER BY r.remind_at ASC
                """,
                (now_utc_iso,),
            )
            rows = await cur.fetchall()
            return [dict(r) for r in rows]

    async def mark_reminder_sent(self, reminder_id: int) -> None:
        async with aiosqlite.connect(self.db_path) as conn:
            await conn.execute(
                "UPDATE reminders SET is_sent = 1 WHERE id = ?",
                (reminder_id,),
            )
            await conn.commit()

    async def reschedule_reminder(self, reminder_id: int, next_remind_at_utc_iso: str) -> None:
        async with aiosqlite.connect(self.db_path) as conn:
            await conn.execute(
                "UPDATE reminders SET remind_at = ?, is_sent = 0 WHERE id = ?",
                (next_remind_at_utc_iso, reminder_id),
            )
            await conn.commit()
