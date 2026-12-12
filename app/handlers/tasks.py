from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.config import Settings
from app.database import Database
from app.handlers.common import build_tasks_view, safe_edit
from app.keyboards import cancel_kb
from app.states import TaskStates

router = Router(name="tasks")


@router.callback_query(F.data == "menu:tasks")
async def cb_tasks_menu(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
) -> None:
    await state.clear()
    text, kb = await build_tasks_view(db, callback.from_user.id)
    if callback.message:
        await safe_edit(callback.message, text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "task:add")
async def cb_task_add(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(TaskStates.waiting_title)
    if callback.message:
        await safe_edit(
            callback.message,
            "✍️ <b>Новая задача</b>\n\nНапиши текст задачи одним сообщением:",
            reply_markup=cancel_kb("menu:tasks"),
        )
    await callback.answer()


@router.message(TaskStates.waiting_title, F.text)
async def msg_task_title(
    message: Message,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    title = (message.text or "").strip()
    if not title:
        await message.answer("Текст задачи не может быть пустым. Попробуй ещё раз:")
        return

    user = message.from_user
    if not user:
        return
    await db.ensure_user(user.id, user.full_name, settings.default_timezone)
    await db.add_task(user.id, title[:200])
    await state.clear()

    text, kb = await build_tasks_view(db, user.id)
    await message.answer(
        f"✅ Задача добавлена: <i>{html.escape(title[:200])}</i>\n\n{text}",
        reply_markup=kb,
    )


@router.message(Command("task"))
async def cmd_task(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
) -> None:
    user = message.from_user
    if not user:
        return
    await db.ensure_user(user.id, user.full_name, settings.default_timezone)

    title = (command.args or "").strip()
    if not title:
        text, kb = await build_tasks_view(db, user.id)
        await message.answer(text, reply_markup=kb)
        return

    await db.add_task(user.id, title[:200])
    text, kb = await build_tasks_view(db, user.id)
    await message.answer(
        f"✅ Задача добавлена: <i>{html.escape(title[:200])}</i>\n\n{text}",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("task:toggle:"))
async def cb_task_toggle(callback: CallbackQuery, db: Database) -> None:
    task_id = int(callback.data.split(":")[2])
    await db.toggle_task(callback.from_user.id, task_id)
    text, kb = await build_tasks_view(db, callback.from_user.id)
    if callback.message:
        await safe_edit(callback.message, text, reply_markup=kb)
    await callback.answer("Статус обновлён")


@router.callback_query(F.data.startswith("task:del:"))
async def cb_task_delete(callback: CallbackQuery, db: Database) -> None:
    task_id = int(callback.data.split(":")[2])
    await db.delete_task(callback.from_user.id, task_id)
    text, kb = await build_tasks_view(db, callback.from_user.id)
    if callback.message:
        await safe_edit(callback.message, text, reply_markup=kb)
    await callback.answer("Задача удалена")


@router.callback_query(F.data == "task:clear_done")
async def cb_task_clear_done(callback: CallbackQuery, db: Database) -> None:
    removed = await db.clear_done_tasks(callback.from_user.id)
    text, kb = await build_tasks_view(db, callback.from_user.id)
    if callback.message:
        await safe_edit(callback.message, text, reply_markup=kb)
    await callback.answer(f"Удалено выполненных: {removed}")
