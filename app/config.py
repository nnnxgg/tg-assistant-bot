from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True, slots=True)
class Settings:
    bot_token: str
    default_timezone: str
    database_path: Path
    gemini_api_key: str | None
    gemini_model: str
    openai_api_key: str | None
    openai_base_url: str
    openai_model: str

    @property
    def ai_enabled(self) -> bool:
        return bool(self.gemini_api_key or self.openai_api_key)

    @property
    def ai_provider_label(self) -> str:
        if self.gemini_api_key:
            return f"Gemini ({self.gemini_model})"
        if self.openai_api_key:
            return f"OpenAI-compatible ({self.openai_model})"
        return "не настроен"


def load_settings() -> Settings:
    load_dotenv(BASE_DIR / ".env")

    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token or bot_token == "your_telegram_bot_token_here":
        raise RuntimeError(
            "Не задан BOT_TOKEN. Скопируй .env.example в .env и вставь токен от @BotFather."
        )

    tz_name = os.getenv("DEFAULT_TIMEZONE", "Europe/Warsaw").strip() or "Europe/Warsaw"
    try:
        ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz_name = "UTC"

    raw_db_path = os.getenv("DATABASE_PATH", "data/bot.db").strip() or "data/bot.db"
    db_path = Path(raw_db_path)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip() or None
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"

    openai_key = os.getenv("OPENAI_API_KEY", "").strip() or None
    openai_base_url = (
        os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
        or "https://api.openai.com/v1"
    )
    openai_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"

    return Settings(
        bot_token=bot_token,
        default_timezone=tz_name,
        database_path=db_path,
        gemini_api_key=gemini_key,
        gemini_model=gemini_model,
        openai_api_key=openai_key,
        openai_base_url=openai_base_url,
        openai_model=openai_model,
    )
