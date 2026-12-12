from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.services.time_parser import (
    format_local_time,
    next_daily_occurrence,
    parse_reminder_time,
)

try:
    import aiosqlite  # noqa: F401
    from app.database import Database

    HAS_AIOSQLITE = True
except ImportError:
    HAS_AIOSQLITE = False

try:
    from app.handlers.reminders import _split_remind_command

    HAS_AIOGRAM = True
except ImportError:
    HAS_AIOGRAM = False


class TimeParserTests(unittest.TestCase):
    def setUp(self) -> None:
        # 2026-12-12 12:00:00 UTC (13:00 in Europe/Warsaw)
        self.now = datetime(2026, 12, 12, 12, 0, 0, tzinfo=timezone.utc)

    def test_relative_minutes_and_hours(self) -> None:
        parsed = parse_reminder_time("15м", "UTC", now_utc=self.now)
        self.assertFalse(parsed.repeat_daily)
        self.assertEqual(parsed.remind_at_utc, self.now + timedelta(minutes=15))

        parsed_combo = parse_reminder_time("через 1ч 30м", "UTC", now_utc=self.now)
        self.assertEqual(parsed_combo.remind_at_utc, self.now + timedelta(hours=1, minutes=30))

    def test_time_only_today_and_rollover(self) -> None:
        same_day = parse_reminder_time("18:30", "UTC", now_utc=self.now)
        self.assertEqual(same_day.remind_at_utc, datetime(2026, 12, 12, 18, 30, tzinfo=timezone.utc))

        next_day = parse_reminder_time("09:00", "UTC", now_utc=self.now)
        self.assertEqual(next_day.remind_at_utc, datetime(2026, 12, 13, 9, 0, tzinfo=timezone.utc))

    def test_date_and_time(self) -> None:
        parsed = parse_reminder_time("25.12 10:00", "UTC", now_utc=self.now)
        self.assertEqual(parsed.remind_at_utc, datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc))

    def test_daily_reminder(self) -> None:
        parsed = parse_reminder_time("каждый день 09:00", "UTC", now_utc=self.now)
        self.assertTrue(parsed.repeat_daily)
        self.assertEqual(parsed.daily_time, "09:00")
        self.assertEqual(parsed.remind_at_utc, datetime(2026, 12, 13, 9, 0, tzinfo=timezone.utc))

        next_run = next_daily_occurrence("09:00", "UTC", parsed.remind_at_utc)
        self.assertEqual(next_run, datetime(2026, 12, 14, 9, 0, tzinfo=timezone.utc))

    def test_invalid_inputs_raise(self) -> None:
        for bad in ("", "5с", "25:99", "завтра утром", "15м лишнее"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_reminder_time(bad, "UTC", now_utc=self.now)

    def test_format_local_time(self) -> None:
        today_iso = datetime(2026, 12, 12, 18, 30, tzinfo=timezone.utc).isoformat()
        self.assertEqual(format_local_time(today_iso, "UTC", now_utc=self.now), "сегодня в 18:30")

        tomorrow_iso = datetime(2026, 12, 13, 9, 5, tzinfo=timezone.utc).isoformat()
        self.assertEqual(format_local_time(tomorrow_iso, "UTC", now_utc=self.now), "завтра в 09:05")


@unittest.skipUnless(HAS_AIOSQLITE, "aiosqlite is not installed")
class DatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self._tmp.name) / "test.db")
        await self.db.init()

    async def asyncTearDown(self) -> None:
        self._tmp.cleanup()

    async def test_tasks_notes_reminders_and_isolation(self) -> None:
        await self.db.ensure_user(101, "Dima", "UTC")
        await self.db.ensure_user(202, "Other", "UTC")

        # Tasks
        t1 = await self.db.add_task(101, "Сделать лабораторную")
        t2 = await self.db.add_task(101, "Сходить в зал")
        await self.db.add_task(202, "Чужая задача")

        # User 202 cannot toggle user 101's task
        self.assertFalse(await self.db.toggle_task(202, t1))
        self.assertTrue(await self.db.toggle_task(101, t1))

        counts = await self.db.get_dashboard_counts(101)
        self.assertEqual(counts["active_tasks"], 1)
        self.assertEqual(counts["done_tasks"], 1)

        removed = await self.db.clear_done_tasks(101)
        self.assertEqual(removed, 1)
        self.assertEqual([t["id"] for t in await self.db.list_tasks(101)], [t2])

        # Notes
        n1 = await self.db.add_note(101, "Python", "Выучить asyncio и aiogram 3")
        self.assertEqual(len(await self.db.list_notes(101, query="aiogram")), 1)
        self.assertEqual(len(await self.db.list_notes(202, query="aiogram")), 0)
        note = await self.db.get_note(101, n1)
        self.assertIsNotNone(note)
        self.assertEqual(note["title"], "Python")

        # Reminders
        past_iso = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        future_iso = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        r_due = await self.db.add_reminder(101, "Попить воды", past_iso)
        await self.db.add_reminder(101, "Вечерний план", future_iso)

        due = await self.db.get_due_reminders(datetime.now(timezone.utc).isoformat())
        self.assertEqual([r["id"] for r in due], [r_due])

        await self.db.mark_reminder_sent(r_due)
        self.assertEqual(await self.db.get_due_reminders(datetime.now(timezone.utc).isoformat()), [])


@unittest.skipUnless(HAS_AIOGRAM, "aiogram is not installed")
class CommandSplitTests(unittest.TestCase):
    def test_split_remind_command(self) -> None:
        parsed, text = _split_remind_command("15м проверить код", "UTC")
        self.assertEqual(text, "проверить код")
        self.assertFalse(parsed.repeat_daily)

        parsed2, text2 = _split_remind_command("каждый день 09:00 зарядка", "UTC")
        self.assertEqual(text2, "зарядка")
        self.assertTrue(parsed2.repeat_daily)
        self.assertEqual(parsed2.daily_time, "09:00")


if __name__ == "__main__":
    unittest.main()
