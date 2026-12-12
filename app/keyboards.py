from __future__ import annotations

from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.services.time_parser import format_local_time


def _short(text: str, limit: int = 28) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def main_menu_kb(counts: dict[str, int]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text=f"✅ Задачи ({counts['active_tasks']})",
        callback_data="menu:tasks",
    )
    builder.button(
        text=f"📝 Заметки ({counts['notes']})",
        callback_data="menu:notes",
    )
    builder.button(
        text=f"⏰ Напоминания ({counts['active_reminders']})",
        callback_data="menu:reminders",
    )
    builder.button(text="🤖 ИИ-помощник", callback_data="menu:ai")
    builder.button(text="🌤 Погода", callback_data="menu:weather")
    builder.button(text="⚙️ Часовой пояс", callback_data="menu:timezone")
    builder.adjust(2, 2, 2)
    return builder.as_markup()


def cancel_kb(back_to: str = "menu:main") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data=f"cancel:{back_to}")]
        ]
    )


def tasks_menu_kb(tasks: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    has_done = False

    for task in tasks:
        is_done = bool(task["is_done"])
        has_done = has_done or is_done
        mark = "☑️" if is_done else "⬜"
        builder.row(
            InlineKeyboardButton(
                text=f"{mark} {_short(task['title'], 32)}",
                callback_data=f"task:toggle:{task['id']}",
            ),
            InlineKeyboardButton(
                text="🗑",
                callback_data=f"task:del:{task['id']}",
            ),
        )

    action_row = [InlineKeyboardButton(text="➕ Добавить задачу", callback_data="task:add")]
    if has_done:
        action_row.append(
            InlineKeyboardButton(text="🧹 Очистить готовые", callback_data="task:clear_done")
        )
    builder.row(*action_row)
    builder.row(InlineKeyboardButton(text="⬅️ В меню", callback_data="menu:main"))
    return builder.as_markup()


def notes_menu_kb(notes: list[dict[str, Any]], is_search: bool = False) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for note in notes:
        builder.row(
            InlineKeyboardButton(
                text=f"📄 {_short(note['title'], 34)}",
                callback_data=f"note:view:{note['id']}",
            )
        )

    controls = [
        InlineKeyboardButton(text="➕ Новая заметка", callback_data="note:add"),
        InlineKeyboardButton(text="🔍 Поиск", callback_data="note:search"),
    ]
    builder.row(*controls)

    if is_search:
        builder.row(InlineKeyboardButton(text="📋 Все заметки", callback_data="menu:notes"))
    builder.row(InlineKeyboardButton(text="⬅️ В меню", callback_data="menu:main"))
    return builder.as_markup()


def note_detail_kb(note_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🗑 Удалить", callback_data=f"note:del:{note_id}"),
                InlineKeyboardButton(text="⬅️ К заметкам", callback_data="menu:notes"),
            ]
        ]
    )


def reminders_menu_kb(
    reminders: list[dict[str, Any]],
    tz_name: str,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for item in reminders:
        prefix = "🔁" if item["repeat_daily"] else "⏰"
        when = (
            f"ежедн. {item['daily_time']}"
            if item["repeat_daily"] and item["daily_time"]
            else format_local_time(item["remind_at"], tz_name)
        )
        builder.row(
            InlineKeyboardButton(
                text=f"{prefix} {when} — {_short(item['text'], 20)}",
                callback_data=f"rem:info:{item['id']}",
            ),
            InlineKeyboardButton(
                text="🗑",
                callback_data=f"rem:del:{item['id']}",
            ),
        )

    builder.row(InlineKeyboardButton(text="➕ Новое напоминание", callback_data="rem:add"))
    builder.row(InlineKeyboardButton(text="⬅️ В меню", callback_data="menu:main"))
    return builder.as_markup()


def reminder_quick_time_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⏱ Через 15м", callback_data="rem:preset:15m"),
                InlineKeyboardButton(text="⏱ Через 1ч", callback_data="rem:preset:1h"),
                InlineKeyboardButton(text="⏱ Через 3ч", callback_data="rem:preset:3h"),
            ],
            [
                InlineKeyboardButton(text="🌅 Завтра 09:00", callback_data="rem:preset:09:00"),
                InlineKeyboardButton(text="🔁 Каждый день 09:00", callback_data="rem:preset:daily_09:00"),
            ],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel:menu:reminders")],
        ]
    )


def ai_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🧹 Очистить контекст", callback_data="ai:clear"),
                InlineKeyboardButton(text="⬅️ В меню", callback_data="menu:main"),
            ]
        ]
    )


def weather_menu_kb(has_city: bool) -> InlineKeyboardMarkup:
    rows = []
    if has_city:
        rows.append(
            [
                InlineKeyboardButton(text="🔄 Обновить", callback_data="weather:refresh"),
                InlineKeyboardButton(text="🏙 Другой город", callback_data="weather:change"),
            ]
        )
    else:
        rows.append(
            [InlineKeyboardButton(text="🏙 Указать город", callback_data="weather:change")]
        )
    rows.append([InlineKeyboardButton(text="⬅️ В меню", callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def timezone_menu_kb() -> InlineKeyboardMarkup:
    presets = [
        ("🇵🇱 Варшава", "Europe/Warsaw"),
        ("🇺🇦 Киев", "Europe/Kyiv"),
        ("🇷🇺 Москва", "Europe/Moscow"),
        ("🇬🇧 Лондон", "Europe/London"),
    ]
    builder = InlineKeyboardBuilder()
    for label, tz in presets:
        builder.button(text=label, callback_data=f"tz:set:{tz}")
    builder.adjust(2, 2)
    builder.row(InlineKeyboardButton(text="⬅️ В меню", callback_data="menu:main"))
    return builder.as_markup()
