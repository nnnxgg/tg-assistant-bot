from __future__ import annotations

import html
import logging
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram import F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.config import Settings
from app.database import Database
from app.handlers.common import build_main_menu, safe_edit
from app.keyboards import ai_menu_kb, cancel_kb, timezone_menu_kb, weather_menu_kb
from app.services.ai_client import AIClient
from app.services.weather import WeatherReport, fetch_weather
from app.states import ToolsStates

logger = logging.getLogger(__name__)
router = Router(name="tools")


def _format_weather(report: WeatherReport) -> str:
    place = f"{report.city}, {report.country}" if report.country else report.city
    return (
        f"{report.icon} <b>Погода: {html.escape(place)}</b>\n\n"
        f"• Состояние: {html.escape(report.description)}\n"
        f"• Температура: <b>{report.temperature:+.1f}°C</b> (ощущается как {report.feels_like:+.1f}°C)\n"
        f"• Влажность: {report.humidity}%\n"
        f"• Ветер: {report.wind_speed:.1f} м/с"
    )


# ---------- ИИ-помощник ----------


@router.callback_query(F.data == "menu:ai")
async def cb_ai_menu(
    callback: CallbackQuery,
    state: FSMContext,
    ai_client: AIClient,
) -> None:
    await state.set_state(ToolsStates.ai_chat)
    status = (
        f"подключён: <code>{html.escape(ai_client.provider_label)}</code>"
        if ai_client.is_configured
        else "<b>не настроен</b> (добавь <code>GEMINI_API_KEY</code> или <code>OPENAI_API_KEY</code> в <code>.env</code>)"
    )
    text = (
        "🤖 <b>ИИ-помощник</b>\n\n"
        f"Статус: {status}\n\n"
        "Просто напиши вопрос в чат — я отвечу и запомню контекст диалога.\n"
        "Чтобы выйти, нажми <b>«⬅️ В меню»</b> или отправь <code>/menu</code>."
    )
    if callback.message:
        await safe_edit(callback.message, text, reply_markup=ai_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "ai:clear")
async def cb_ai_clear(callback: CallbackQuery, ai_client: AIClient) -> None:
    ai_client.clear_history(callback.from_user.id)
    await callback.answer("Контекст диалога очищен", show_alert=False)


async def _reply_with_ai(message: Message, prompt: str, ai_client: AIClient) -> None:
    user = message.from_user
    if not user:
        return
    if message.bot:
        await message.bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.TYPING)

    try:
        answer = await ai_client.ask(user.id, prompt)
    except Exception as exc:
        logger.exception("Ошибка запроса к ИИ")
        await message.answer(
            f"⚠️ Не удалось получить ответ от ИИ:\n<code>{html.escape(str(exc)[:300])}</code>",
            reply_markup=ai_menu_kb(),
        )
        return

    safe_answer = html.escape(answer[:3900])
    await message.answer(f"🤖 {safe_answer}", reply_markup=ai_menu_kb())


@router.message(Command("ai"))
async def cmd_ai(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    ai_client: AIClient,
) -> None:
    prompt = (command.args or "").strip()
    if not prompt:
        await state.set_state(ToolsStates.ai_chat)
        await message.answer(
            "🤖 Режим чата с ИИ включён. Напиши свой вопрос:",
            reply_markup=ai_menu_kb(),
        )
        return
    await _reply_with_ai(message, prompt, ai_client)


@router.message(ToolsStates.ai_chat, F.text & ~F.text.startswith("/"))
async def msg_ai_chat(message: Message, ai_client: AIClient) -> None:
    prompt = (message.text or "").strip()
    if not prompt:
        return
    await _reply_with_ai(message, prompt, ai_client)


# ---------- Погода (Open-Meteo API без ключа) ----------


@router.callback_query(F.data == "menu:weather")
async def cb_weather_menu(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
) -> None:
    await state.clear()
    city = await db.get_user_city(callback.from_user.id)
    if not city:
        await state.set_state(ToolsStates.waiting_city)
        if callback.message:
            await safe_edit(
                callback.message,
                "🌤 <b>Погода</b>\n\nНапиши название своего города (например: <code>Варшава</code> или <code>Warsaw</code>):",
                reply_markup=cancel_kb("menu:main"),
            )
        await callback.answer()
        return

    await callback.answer("Обновляю погоду…")
    try:
        report = await fetch_weather(city)
        text = _format_weather(report)
    except Exception as exc:
        text = f"⚠️ Не удалось получить погоду для «{html.escape(city)}»:\n{html.escape(str(exc))}"

    if callback.message:
        await safe_edit(callback.message, text, reply_markup=weather_menu_kb(has_city=True))


@router.callback_query(F.data == "weather:refresh")
async def cb_weather_refresh(callback: CallbackQuery, db: Database) -> None:
    city = await db.get_user_city(callback.from_user.id)
    if not city:
        await callback.answer("Сначала укажи город", show_alert=True)
        return

    try:
        report = await fetch_weather(city)
        text = _format_weather(report)
    except Exception as exc:
        text = f"⚠️ Ошибка обновления погоды: {html.escape(str(exc))}"

    if callback.message:
        await safe_edit(callback.message, text, reply_markup=weather_menu_kb(has_city=True))
    await callback.answer("Обновлено")


@router.callback_query(F.data == "weather:change")
async def cb_weather_change(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ToolsStates.waiting_city)
    if callback.message:
        await safe_edit(
            callback.message,
            "🏙 Введи название города для прогноза погоды:",
            reply_markup=cancel_kb("menu:main"),
        )
    await callback.answer()


@router.message(ToolsStates.waiting_city, F.text)
async def msg_weather_city(
    message: Message,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    city = (message.text or "").strip()
    user = message.from_user
    if not user or not city:
        return

    await db.ensure_user(user.id, user.full_name, settings.default_timezone)
    try:
        report = await fetch_weather(city)
    except LookupError as exc:
        await message.answer(f"❓ {html.escape(str(exc))}", reply_markup=cancel_kb("menu:main"))
        return
    except Exception as exc:
        await message.answer(
            f"⚠️ Не удалось загрузить погоду: {html.escape(str(exc))}",
            reply_markup=cancel_kb("menu:main"),
        )
        return

    await db.set_user_city(user.id, report.city)
    await state.clear()
    await message.answer(_format_weather(report), reply_markup=weather_menu_kb(has_city=True))


@router.message(Command("weather"))
async def cmd_weather(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
) -> None:
    user = message.from_user
    if not user:
        return
    await db.ensure_user(user.id, user.full_name, settings.default_timezone)

    city = (command.args or "").strip() or await db.get_user_city(user.id)
    if not city:
        await message.answer("Укажи город: <code>/weather Варшава</code>")
        return

    try:
        report = await fetch_weather(city)
    except Exception as exc:
        await message.answer(f"⚠️ {html.escape(str(exc))}")
        return

    await db.set_user_city(user.id, report.city)
    await message.answer(_format_weather(report), reply_markup=weather_menu_kb(has_city=True))


# ---------- Настройка часового пояса ----------


@router.callback_query(F.data == "menu:timezone")
async def cb_timezone_menu(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    await state.set_state(ToolsStates.waiting_timezone)
    current_tz = await db.get_user_timezone(callback.from_user.id, settings.default_timezone)
    text = (
        "⚙️ <b>Часовой пояс</b>\n\n"
        f"Сейчас выбран: <code>{html.escape(current_tz)}</code>\n\n"
        "Выбери город ниже или отправь свой пояс в формате IANA (например <code>Europe/Berlin</code>):"
    )
    if callback.message:
        await safe_edit(callback.message, text, reply_markup=timezone_menu_kb())
    await callback.answer()


@router.callback_query(F.data.startswith("tz:set:"))
async def cb_timezone_set(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    tz_name = callback.data.removeprefix("tz:set:")
    user = callback.from_user
    await db.ensure_user(user.id, user.full_name, settings.default_timezone)
    await db.set_user_timezone(user.id, tz_name)
    await state.clear()

    text, kb = await build_main_menu(db, user.id, user.full_name, settings)
    if callback.message:
        await safe_edit(callback.message, text, reply_markup=kb)
    await callback.answer(f"Часовой пояс: {tz_name}")


@router.message(ToolsStates.waiting_timezone, F.text & ~F.text.startswith("/"))
async def msg_timezone_input(
    message: Message,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    tz_name = (message.text or "").strip()
    try:
        ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        await message.answer(
            "Неизвестный часовой пояс. Пример: <code>Europe/Warsaw</code>, <code>Europe/Kyiv</code>, <code>UTC</code>.",
            reply_markup=timezone_menu_kb(),
        )
        return

    user = message.from_user
    if not user:
        return
    await db.ensure_user(user.id, user.full_name, settings.default_timezone)
    await db.set_user_timezone(user.id, tz_name)
    await state.clear()

    text, kb = await build_main_menu(db, user.id, user.full_name, settings)
    await message.answer(
        f"✅ Часовой пояс обновлён: <code>{html.escape(tz_name)}</code>\n\n{text}",
        reply_markup=kb,
    )
