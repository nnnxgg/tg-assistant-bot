from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.config import Settings
from app.database import Database
from app.handlers.common import build_notes_view, safe_edit
from app.keyboards import cancel_kb, note_detail_kb
from app.services.time_parser import format_local_time
from app.states import NoteStates

router = Router(name="notes")


@router.callback_query(F.data == "menu:notes")
async def cb_notes_menu(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
) -> None:
    await state.clear()
    text, kb = await build_notes_view(db, callback.from_user.id)
    if callback.message:
        await safe_edit(callback.message, text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "note:add")
async def cb_note_add(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(NoteStates.waiting_title)
    if callback.message:
        await safe_edit(
            callback.message,
            "📝 <b>Новая заметка (шаг 1 из 2)</b>\n\nВведи короткий заголовок заметки:",
            reply_markup=cancel_kb("menu:notes"),
        )
    await callback.answer()


@router.message(NoteStates.waiting_title, F.text)
async def msg_note_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if not title:
        await message.answer("Заголовок не может быть пустым. Введи заголовок:")
        return

    await state.update_data(title=title[:120])
    await state.set_state(NoteStates.waiting_content)
    await message.answer(
        f"Заголовок: <b>{html.escape(title[:120])}</b>\n\n"
        "📝 <b>Шаг 2 из 2:</b> теперь отправь текст заметки:",
        reply_markup=cancel_kb("menu:notes"),
    )


@router.message(NoteStates.waiting_content, F.text)
async def msg_note_content(
    message: Message,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    content = (message.text or "").strip()
    if not content:
        await message.answer("Текст заметки не может быть пустым. Отправь текст:")
        return

    user = message.from_user
    if not user:
        return
    data = await state.get_data()
    title = data.get("title", "Без названия")

    await db.ensure_user(user.id, user.full_name, settings.default_timezone)
    await db.add_note(user.id, title, content[:3500])
    await state.clear()

    text, kb = await build_notes_view(db, user.id)
    await message.answer(
        f"📝 Заметка <b>«{html.escape(title)}»</b> сохранена.\n\n{text}",
        reply_markup=kb,
    )


@router.message(Command("note"))
async def cmd_note(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
) -> None:
    user = message.from_user
    if not user:
        return
    await db.ensure_user(user.id, user.full_name, settings.default_timezone)

    raw = (command.args or "").strip()
    if not raw:
        text, kb = await build_notes_view(db, user.id)
        await message.answer(text, reply_markup=kb)
        return

    first_line = raw.splitlines()[0]
    title = first_line[:60]
    await db.add_note(user.id, title, raw[:3500])

    text, kb = await build_notes_view(db, user.id)
    await message.answer(
        f"📝 Заметка сохранена: <b>{html.escape(title)}</b>\n\n{text}",
        reply_markup=kb,
    )


@router.callback_query(F.data == "note:search")
async def cb_note_search(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(NoteStates.waiting_search)
    if callback.message:
        await safe_edit(
            callback.message,
            "🔍 <b>Поиск по заметкам</b>\n\nВведи слово или фразу для поиска:",
            reply_markup=cancel_kb("menu:notes"),
        )
    await callback.answer()


@router.message(NoteStates.waiting_search, F.text)
async def msg_note_search(
    message: Message,
    state: FSMContext,
    db: Database,
) -> None:
    query = (message.text or "").strip()
    await state.clear()
    user = message.from_user
    if not user:
        return
    text, kb = await build_notes_view(db, user.id, query=query)
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("note:view:"))
async def cb_note_view(
    callback: CallbackQuery,
    db: Database,
    settings: Settings,
) -> None:
    note_id = int(callback.data.split(":")[2])
    note = await db.get_note(callback.from_user.id, note_id)
    if not note:
        await callback.answer("Заметка не найдена", show_alert=True)
        return

    tz_name = await db.get_user_timezone(callback.from_user.id, settings.default_timezone)
    created = format_local_time(note["created_at"], tz_name)
    text = (
        f"📄 <b>{html.escape(note['title'])}</b>\n"
        f"<i>Создано: {html.escape(created)}</i>\n\n"
        f"{html.escape(note['content'])}"
    )
    if callback.message:
        await safe_edit(callback.message, text, reply_markup=note_detail_kb(note_id))
    await callback.answer()


@router.callback_query(F.data.startswith("note:del:"))
async def cb_note_delete(callback: CallbackQuery, db: Database) -> None:
    note_id = int(callback.data.split(":")[2])
    await db.delete_note(callback.from_user.id, note_id)
    text, kb = await build_notes_view(db, callback.from_user.id)
    if callback.message:
        await safe_edit(callback.message, text, reply_markup=kb)
    await callback.answer("Заметка удалена")
