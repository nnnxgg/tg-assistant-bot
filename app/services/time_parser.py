from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass(frozen=True, slots=True)
class ParsedReminderTime:
    remind_at_utc: datetime
    repeat_daily: bool = False
    daily_time: str | None = None


_DAILY_RE = re.compile(
    r"^(?:каждый\s+день|ежедневно|daily)\s+(?:в\s+)?(\d{1,2}):(\d{2})$",
    re.IGNORECASE,
)
_TIME_ONLY_RE = re.compile(r"^(?:в\s+)?(\d{1,2}):(\d{2})$", re.IGNORECASE)
_DATE_TIME_RE = re.compile(
    r"^(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?\s+(?:в\s+)?(\d{1,2}):(\d{2})$",
    re.IGNORECASE,
)
_REL_TOKEN_RE = re.compile(
    r"(\d+)\s*(д(?:н(?:ей|я)?|ень)?|d|ч(?:ас(?:ов|а)?)?|h|м(?:ин(?:ут[уы]?)?)?|m|с(?:ек(?:унд[уы]?)?)?|s)\b",
    re.IGNORECASE,
)


def _get_tz(tz_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def next_daily_occurrence(
    daily_time: str,
    tz_name: str,
    after_utc: datetime,
) -> datetime:
    """Вычисляет ближайший запуск ежедневного напоминания строго после after_utc."""
    hour_str, minute_str = daily_time.split(":")
    hour, minute = int(hour_str), int(minute_str)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("Некорректное время. Укажи часы от 00 до 23 и минуты от 00 до 59.")

    tz = _get_tz(tz_name)
    local_now = after_utc.astimezone(tz)
    candidate = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate <= local_now:
        candidate += timedelta(days=1)
    return candidate.astimezone(timezone.utc)


def parse_reminder_time(
    raw: str,
    tz_name: str,
    now_utc: datetime | None = None,
) -> ParsedReminderTime:
    """
    Парсит время напоминания из текста пользователя.

    Примеры:
    - '15м', '2ч', '1ч 30м', 'через 10 мин', '1д'
    - '19:30' (сегодня или завтра, если время уже прошло)
    - '25.12 10:00' или '25.12.2026 10:00'
    - 'каждый день 09:00' / 'ежедневно 09:00'
    """
    text = raw.strip()
    if not text:
        raise ValueError("Укажи время, например: 15м, 19:30 или каждый день 09:00")

    now = now_utc or datetime.now(timezone.utc)
    tz = _get_tz(tz_name)
    local_now = now.astimezone(tz)

    # 1. Ежедневное напоминание
    daily_match = _DAILY_RE.match(text)
    if daily_match:
        hour, minute = int(daily_match.group(1)), int(daily_match.group(2))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError("Некорректное время. Пример: каждый день 09:00")
        daily_str = f"{hour:02d}:{minute:02d}"
        target_utc = next_daily_occurrence(daily_str, tz_name, now)
        return ParsedReminderTime(
            remind_at_utc=target_utc,
            repeat_daily=True,
            daily_time=daily_str,
        )

    # 2. Точное время сегодня/завтра (HH:MM)
    time_match = _TIME_ONLY_RE.match(text)
    if time_match:
        hour, minute = int(time_match.group(1)), int(time_match.group(2))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError("Некорректное время. Часы: 00–23, минуты: 00–59.")
        candidate = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= local_now:
            candidate += timedelta(days=1)
        return ParsedReminderTime(remind_at_utc=candidate.astimezone(timezone.utc))

    # 3. Дата и время (DD.MM HH:MM или DD.MM.YYYY HH:MM)
    dt_match = _DATE_TIME_RE.match(text)
    if dt_match:
        day = int(dt_match.group(1))
        month = int(dt_match.group(2))
        year = int(dt_match.group(3)) if dt_match.group(3) else local_now.year
        hour = int(dt_match.group(4))
        minute = int(dt_match.group(5))
        try:
            candidate = datetime(year, month, day, hour, minute, tzinfo=tz)
        except ValueError as exc:
            raise ValueError("Некорректная дата или время. Пример: 25.12 10:00") from exc

        if not dt_match.group(3) and candidate <= local_now:
            try:
                candidate = candidate.replace(year=year + 1)
            except ValueError as exc:
                raise ValueError("Эта дата уже прошла.") from exc

        if candidate <= local_now:
            raise ValueError("Указанное время уже в прошлом.")

        return ParsedReminderTime(remind_at_utc=candidate.astimezone(timezone.utc))

    # 4. Относительное время (через 15м, 2ч 30м, 1д и т.д.)
    cleaned = re.sub(r"^через\s+", "", text, flags=re.IGNORECASE).strip()
    tokens = list(_REL_TOKEN_RE.finditer(cleaned))
    if tokens:
        # Убеждаемся, что в строке нет лишнего нераспознанного мусора
        leftover = _REL_TOKEN_RE.sub("", cleaned).strip(" ,")
        if not leftover:
            delta = timedelta()
            for match in tokens:
                value = int(match.group(1))
                unit = match.group(2).lower()
                if unit.startswith(("д", "d")):
                    delta += timedelta(days=value)
                elif unit.startswith(("ч", "h")):
                    delta += timedelta(hours=value)
                elif unit.startswith(("м", "m")):
                    delta += timedelta(minutes=value)
                elif unit.startswith(("с", "s")):
                    delta += timedelta(seconds=value)

            if delta.total_seconds() < 10:
                raise ValueError("Минимальный интервал напоминания — 10 секунд.")

            return ParsedReminderTime(remind_at_utc=now + delta)

    raise ValueError(
        "Не понял формат времени.\n"
        "Примеры:\n"
        "• <code>15м</code> или <code>2ч 30м</code>\n"
        "• <code>19:30</code>\n"
        "• <code>25.12 10:00</code>\n"
        "• <code>каждый день 09:00</code>"
    )


def format_local_time(utc_iso: str, tz_name: str, now_utc: datetime | None = None) -> str:
    """Форматирует UTC ISO-строку в понятное локальное время."""
    tz = _get_tz(tz_name)
    target = datetime.fromisoformat(utc_iso).astimezone(tz)
    now_local = (now_utc or datetime.now(timezone.utc)).astimezone(tz)

    time_part = target.strftime("%H:%M")
    if target.date() == now_local.date():
        return f"сегодня в {time_part}"
    if target.date() == (now_local + timedelta(days=1)).date():
        return f"завтра в {time_part}"
    return target.strftime("%d.%m.%Y %H:%M")
