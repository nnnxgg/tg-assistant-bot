from __future__ import annotations

import asyncio
import html
import logging
from datetime import datetime, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

from app.database import Database
from app.services.time_parser import next_daily_occurrence

logger = logging.getLogger(__name__)


class ReminderScheduler:
    """Фоновый цикл, который проверяет SQLite и рассылает сработавшие напоминания."""

    def __init__(
        self,
        bot: Bot,
        db: Database,
        default_timezone: str,
        poll_interval: float = 10.0,
    ) -> None:
        self.bot = bot
        self.db = db
        self.default_timezone = default_timezone
        self.poll_interval = poll_interval
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run(), name="reminder-scheduler")
            logger.info("Планировщик напоминаний запущен (интервал %.0fс)", self.poll_interval)

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            logger.info("Планировщик напоминаний остановлен")

    async def _run(self) -> None:
        while True:
            try:
                await self._tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Ошибка в цикле планировщика напоминаний")
            await asyncio.sleep(self.poll_interval)

    async def _tick(self) -> None:
        now = datetime.now(timezone.utc)
        due = await self.db.get_due_reminders(now.isoformat())
        for item in due:
            await self._dispatch_reminder(item, now)

    async def _dispatch_reminder(self, item: dict, now: datetime) -> None:
        reminder_id = item["id"]
        user_id = item["user_id"]
        safe_text = html.escape(item["text"])
        repeat_daily = bool(item["repeat_daily"])
        daily_time = item["daily_time"]
        tz_name = item.get("timezone") or self.default_timezone

        header = "🔁 <b>Ежедневное напоминание</b>" if repeat_daily else "⏰ <b>Напоминание</b>"
        message_text = f"{header}\n\n{safe_text}"

        try:
            await self.bot.send_message(chat_id=user_id, text=message_text)
        except (TelegramForbiddenError, TelegramBadRequest) as exc:
            logger.warning("Не удалось отправить напоминание #%s пользователю %s: %s", reminder_id, user_id, exc)
            await self.db.mark_reminder_sent(reminder_id)
            return
        except Exception:
            logger.exception("Временная ошибка отправки напоминания #%s", reminder_id)
            return

        if repeat_daily and daily_time:
            next_run = next_daily_occurrence(daily_time, tz_name, now)
            await self.db.reschedule_reminder(reminder_id, next_run.isoformat())
        else:
            await self.db.mark_reminder_sent(reminder_id)
