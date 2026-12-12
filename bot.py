from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from app.config import load_settings
from app.database import Database
from app.handlers import build_root_router
from app.services.ai_client import AIClient
from app.services.scheduler import ReminderScheduler


async def _set_bot_commands(bot: Bot) -> None:
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Главное меню"),
            BotCommand(command="task", description="Добавить или открыть задачи"),
            BotCommand(command="note", description="Сохранить или открыть заметки"),
            BotCommand(command="remind", description="Поставить напоминание"),
            BotCommand(command="ai", description="Спросить ИИ-помощника"),
            BotCommand(command="weather", description="Погода в городе"),
            BotCommand(command="help", description="Справка по командам"),
            BotCommand(command="cancel", description="Отменить текущее действие"),
        ]
    )


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        stream=sys.stdout,
    )

    settings = load_settings()
    db = Database(settings.database_path)
    await db.init()

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    ai_client = AIClient(settings)
    scheduler = ReminderScheduler(
        bot=bot,
        db=db,
        default_timezone=settings.default_timezone,
        poll_interval=10.0,
    )

    dp = Dispatcher()
    dp["db"] = db
    dp["settings"] = settings
    dp["ai_client"] = ai_client
    dp.include_router(build_root_router())

    await _set_bot_commands(bot)
    scheduler.start()
    logging.info("Бот запущен (ИИ: %s)", settings.ai_provider_label)

    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await scheduler.stop()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
