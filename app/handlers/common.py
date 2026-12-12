from __future__ import annotations

import html
from typing import Any

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardMarkup, Message

from app.config import Settings
from app.database import Database
from app.keyboards import (
    main_menu_kb,
    notes_menu_kb,
    reminders_menu_kb,
    tasks_menu_kb,
)


async def safe_edit(
    message: Message,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Редактирует сообщение, игнорируя ошибку 'message is not modified'."""
    try:
        await message.edit_text(text, reply_markup=reply_markup)
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise


async def build_main_menu(
    db: Database,
    user_id: int,
    full_name: str,
    settings: Settings,
) -> tuple[str, InlineKeyboardMarkup]:
    await db.ensure_user(user_id, full_name, settings.default_timezone)
    counts = await db.get_dashboard_counts(user_id)
    tz_name = await db.get_user_timezone(user_id, settings.default_timezone)

    safe_name = html.escape(full_name or "друг")
    text = (
        f"👋 <b>Привет, {safe_name}!</b>\n"
        f"Твой личный помощник готов к работе.\n\n"
        f"📊 <b>Сводка:</b>\n"
        f"• Активных задач: <b>{counts['active_tasks']}</b> (готово: {counts['done_tasks']})\n"
        f"• Заметок: <b>{counts['notes']}</b>\n"
        f"• Напоминаний: <b>{counts['active_reminders']}</b>\n"
        f"• Часовой пояс: <code>{html.escape(tz_name)}</code>\n\n"
        f"Выбери раздел ниже или используй команды (<code>/help</code>)."
    )
    return text, main_menu_kb(counts)


async def build_tasks_view(db: Database, user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    tasks = await db.list_tasks(user_id)
    if not tasks:
        text = (
            "✅ <b>Задачи</b>\n\n"
            "Список пока пуст.\n"
            "Нажми <b>«➕ Добавить задачу»</b> или напиши <code>/task Купить кофе</code>."
        )
    else:
        active = sum(1 for t in tasks if not t["is_done"])
        done = len(tasks) - active
        text = (
            f"✅ <b>Задачи</b> — активных: <b>{active}</b>, готово: <b>{done}</b>\n\n"
            "Нажми на задачу, чтобы отметить её выполненной, или на 🗑 для удаления."
        )
    return text, tasks_menu_kb(tasks)


async def build_notes_view(
    db: Database,
    user_id: int,
    query: str | None = None,
) -> tuple[str, InlineKeyboardMarkup]:
    notes = await db.list_notes(user_id, query=query)
    if query:
        safe_q = html.escape(query)
        if not notes:
            text = f"🔍 По запросу <b>«{safe_q}»</b> ничего не найдено."
        else:
            text = f"🔍 <b>Результаты поиска «{safe_q}»</b> ({len(notes)}):"
        return text, notes_menu_kb(notes, is_search=True)

    if not notes:
        text = (
            "📝 <b>Заметки</b>\n\n"
            "Заметок пока нет.\n"
            "Нажми <b>«➕ Новая заметка»</b> или напиши <code>/note Идея для проекта</code>."
        )
    else:
        text = (
            f"📝 <b>Заметки</b> ({len(notes)})\n\n"
            "Выбери заметку, чтобы открыть полный текст."
        )
    return text, notes_menu_kb(notes, is_search=False)


async def build_reminders_view(
    db: Database,
    user_id: int,
    default_timezone: str,
) -> tuple[str, InlineKeyboardMarkup]:
    tz_name = await db.get_user_timezone(user_id, default_timezone)
    reminders: list[dict[str, Any]] = await db.list_reminders(user_id)

    if not reminders:
        text = (
            "⏰ <b>Напоминания</b>\n\n"
            f"Активных напоминаний нет (часовой пояс: <code>{html.escape(tz_name)}</code>).\n"
            "Нажми <b>«➕ Новое напоминание»</b> или напиши:\n"
            "<code>/remind 15м проверить код</code>\n"
            "<code>/remind каждый день 09:00 зарядка</code>"
        )
    else:
        text = (
            f"⏰ <b>Активные напоминания</b> ({len(reminders)})\n"
            f"Часовой пояс: <code>{html.escape(tz_name)}</code>\n\n"
            "Нажми 🗑, чтобы отменить напоминание."
        )
    return text, reminders_menu_kb(reminders, tz_name)
