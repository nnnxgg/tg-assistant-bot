from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.config import Settings
from app.database import Database
from app.handlers.common import build_reminders_view, safe_edit
from app.keyboards import cancel_kb, reminder_quick_time_kb
from app.services.time_parser import ParsedReminderTime, format_local_time, parse_reminder_time
from app.states import ReminderStates

router = Router(name="reminders")

_PRESET_MAP = {
    "15m": "15м",
    "1h": "1ч",
    "3h": "3ч",
    "09:00": "09:00",
    "daily_09:00": "каждый день 09:00",
}


def _split_remind_command(args: str, tz_name: str) -> tuple[ParsedReminderTime, str]:
    """Пытается отделить префикс времени (1–3 слова) от текста напоминания."""
    parts = args.split()
    for count in (3, 2, 1):
        if len(parts) <= count:
            continue
        time_part = " ".join(parts[:count])
        text_part = " ".join(parts[count:]).strip()
        if not text_part:
            continue
        try:
            parsed = parse_reminder_time(time_part, tz_name)
            return parsed, text_part
        except ValueError:
            continue

    raise ValueError(
        "Не удалось разобрать команду.\n"
        "Примеры:\n"
        "• <code>/remind 15м проверить код</code>\n"
        "• <code>/remind 19:30 тренировка</code>\n"
        "• <code>/remind 25.12 10:00 поздравить</code>\n"
        "• <code>/remind каждый день 09:00 зарядка</code>"
    )


@router.callback_query(F.data == "menu:reminders")
async def cb_reminders_menu(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    await state.clear()
    text, kb = await build_reminders_view(db, callback.from_user.id, settings.default_timezone)
    if callback.message:
        await safe_edit(callback.message, text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "rem:add")
async def cb_reminder_add(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ReminderStates.waiting_text)
    if callback.message:
        await safe_edit(
            callback.message,
            "⏰ <b>Новое напоминание (шаг 1 из 2)</b>\n\nО чём тебе напомнить?",
            reply_markup=cancel_kb("menu:reminders"),
        )
    await callback.answer()


@router.message(ReminderStates.waiting_text, F.text)
async def msg_reminder_text(message: Message, state: FSMContext) -> None:
    rem_text = (message.text or "").strip()
    if not rem_text:
        await message.answer("Текст напоминания не может быть пустым. Напиши текст:")
        return

    await state.update_data(rem_text=rem_text[:500])
    await state.set_state(ReminderStates.waiting_time)
    await message.answer(
        f"Текст: <i>{html.escape(rem_text[:500])}</i>\n\n"
        "⏰ <b>Шаг 2 из 2:</b> выбери кнопку ниже или напиши время вручную:\n"
        "• <code>15м</code>, <code>2ч 30м</code>, <code>1д</code>\n"
        "• <code>19:30</code>\n"
        "• <code>25.12 10:00</code>\n"
        "• <code>каждый день 09:00</code>",
        reply_markup=reminder_quick_time_kb(),
    )


@router.callback_query(ReminderStates.waiting_time, F.data.startswith("rem:preset:"))
async def cb_reminder_preset(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    preset_key = callback.data.removeprefix("rem:preset:")
    raw_time = _PRESET_MAP.get(preset_key)
    if not raw_time:
        await callback.answer("Неизвестный пресет", show_alert=True)
        return

    data = await state.get_data()
    rem_text = data.get("rem_text", "").strip()
    if not rem_text:
        await state.clear()
        await callback.answer("Сессия истекла, начни заново", show_alert=True)
        return

    user = callback.from_user
    await db.ensure_user(user.id, user.full_name, settings.default_timezone)
    tz_name = await db.get_user_timezone(user.id, settings.default_timezone)
    parsed = parse_reminder_time(raw_time, tz_name)

    await db.add_reminder(
        user_id=user.id,
        text=rem_text,
        remind_at_utc_iso=parsed.remind_at_utc.isoformat(),
        repeat_daily=parsed.repeat_daily,
        daily_time=parsed.daily_time,
    )
    await state.clear()

    when = (
        f"каждый день в {parsed.daily_time}"
        if parsed.repeat_daily and parsed.daily_time
        else format_local_time(parsed.remind_at_utc.isoformat(), tz_name)
    )
    list_text, kb = await build_reminders_view(db, user.id, settings.default_timezone)
    if callback.message:
        await safe_edit(
            callback.message,
            f"✅ Напоминание установлено ({html.escape(when)}).\n\n{list_text}",
            reply_markup=kb,
        )
    await callback.answer("Сохранено")


@router.message(ReminderStates.waiting_time, F.text)
async def msg_reminder_time(
    message: Message,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    user = message.from_user
    if not user:
        return
    await db.ensure_user(user.id, user.full_name, settings.default_timezone)
    tz_name = await db.get_user_timezone(user.id, settings.default_timezone)

    try:
        parsed = parse_reminder_time(message.text or "", tz_name)
    except ValueError as exc:
        await message.answer(str(exc), reply_markup=reminder_quick_time_kb())
        return

    data = await state.get_data()
    rem_text = data.get("rem_text", "").strip()
    if not rem_text:
        await state.clear()
        await message.answer("Не найден текст напоминания. Попробуй создать его заново.")
        return

    await db.add_reminder(
        user_id=user.id,
        text=rem_text,
        remind_at_utc_iso=parsed.remind_at_utc.isoformat(),
        repeat_daily=parsed.repeat_daily,
        daily_time=parsed.daily_time,
    )
    await state.clear()

    when = (
        f"каждый день в {parsed.daily_time}"
        if parsed.repeat_daily and parsed.daily_time
        else format_local_time(parsed.remind_at_utc.isoformat(), tz_name)
    )
    list_text, kb = await build_reminders_view(db, user.id, settings.default_timezone)
    await message.answer(
        f"✅ Напоминание установлено ({html.escape(when)}).\n\n{list_text}",
        reply_markup=kb,
    )


@router.message(Command("remind"))
async def cmd_remind(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
) -> None:
    user = message.from_user
    if not user:
        return
    await db.ensure_user(user.id, user.full_name, settings.default_timezone)

    args = (command.args or "").strip()
    if not args:
        text, kb = await build_reminders_view(db, user.id, settings.default_timezone)
        await message.answer(text, reply_markup=kb)
        return

    tz_name = await db.get_user_timezone(user.id, settings.default_timezone)
    try:
        parsed, rem_text = _split_remind_command(args, tz_name)
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await db.add_reminder(
        user_id=user.id,
        text=rem_text[:500],
        remind_at_utc_iso=parsed.remind_at_utc.isoformat(),
        repeat_daily=parsed.repeat_daily,
        daily_time=parsed.daily_time,
    )
    when = (
        f"каждый день в {parsed.daily_time}"
        if parsed.repeat_daily and parsed.daily_time
        else format_local_time(parsed.remind_at_utc.isoformat(), tz_name)
    )
    list_text, kb = await build_reminders_view(db, user.id, settings.default_timezone)
    await message.answer(
        f"✅ Напоминание установлено ({html.escape(when)}): <i>{html.escape(rem_text[:500])}</i>\n\n{list_text}",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("rem:info:"))
async def cb_reminder_info(
    callback: CallbackQuery,
    db: Database,
    settings: Settings,
) -> None:
    rem_id = int(callback.data.split(":")[2])
    reminders = await db.list_reminders(callback.from_user.id)
    target = next((r for r in reminders if r["id"] == rem_id), None)
    if not target:
        await callback.answer("Напоминание уже выполнено или удалено.", show_alert=True)
        return

    tz_name = await db.get_user_timezone(callback.from_user.id, settings.default_timezone)
    when = (
        f"Ежедневно в {target['daily_time']}"
        if target["repeat_daily"] and target["daily_time"]
        else format_local_time(target["remind_at"], tz_name)
    )
    preview = target["text"][:150]
    await callback.answer(f"{when}\n{preview}", show_alert=True)


@router.callback_query(F.data.startswith("rem:del:"))
async def cb_reminder_delete(
    callback: CallbackQuery,
    db: Database,
    settings: Settings,
) -> None:
    rem_id = int(callback.data.split(":")[2])
    await db.delete_reminder(callback.from_user.id, rem_id)
    text, kb = await build_reminders_view(db, callback.from_user.id, settings.default_timezone)
    if callback.message:
        await safe_edit(callback.message, text, reply_markup=kb)
    await callback.answer("Напоминание удалено")
