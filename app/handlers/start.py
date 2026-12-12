from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.config import Settings
from app.database import Database
from app.handlers.common import (
    build_main_menu,
    build_notes_view,
    build_reminders_view,
    build_tasks_view,
    safe_edit,
)

router = Router(name="start")


@router.message(CommandStart())
@router.message(Command("menu"))
async def cmd_start(
    message: Message,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    await state.clear()
    user = message.from_user
    if not user:
        return
    text, kb = await build_main_menu(db, user.id, user.full_name, settings)
    await message.answer(text, reply_markup=kb)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    text = (
        "📖 <b>Справка по командам</b>\n\n"
        "<b>Навигация:</b>\n"
        "• /start или /menu — главное интерактивное меню\n"
        "• /cancel — отменить текущее действие\n\n"
        "<b>Быстрые команды:</b>\n"
        "• <code>/task текст</code> — быстро добавить задачу\n"
        "• <code>/note текст</code> — быстро сохранить заметку\n"
        "• <code>/remind 15м текст</code> — напоминание через 15 минут\n"
        "• <code>/remind 19:30 текст</code> — напоминание на время\n"
        "• <code>/remind каждый день 09:00 текст</code> — ежедневное\n"
        "• <code>/ai вопрос</code> — задать вопрос ИИ\n"
        "• <code>/weather Варшава</code> — погода в городе"
    )
    await message.answer(text)


@router.message(Command("cancel"))
async def cmd_cancel(
    message: Message,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    await state.clear()
    user = message.from_user
    if not user:
        return
    text, kb = await build_main_menu(db, user.id, user.full_name, settings)
    await message.answer("Действие отменено.\n\n" + text, reply_markup=kb)


@router.callback_query(F.data == "menu:main")
async def cb_main_menu(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    await state.clear()
    user = callback.from_user
    text, kb = await build_main_menu(db, user.id, user.full_name, settings)
    if callback.message:
        await safe_edit(callback.message, text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("cancel:"))
async def cb_cancel(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    await state.clear()
    target = callback.data.removeprefix("cancel:") if callback.data else "menu:main"
    user = callback.from_user

    if target == "menu:tasks":
        text, kb = await build_tasks_view(db, user.id)
    elif target == "menu:notes":
        text, kb = await build_notes_view(db, user.id)
    elif target == "menu:reminders":
        text, kb = await build_reminders_view(db, user.id, settings.default_timezone)
    else:
        text, kb = await build_main_menu(db, user.id, user.full_name, settings)

    if callback.message:
        await safe_edit(callback.message, text, reply_markup=kb)
    await callback.answer("Отменено")
