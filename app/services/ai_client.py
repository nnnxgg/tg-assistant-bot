from __future__ import annotations

from collections import defaultdict, deque

import aiohttp

from app.config import Settings

SYSTEM_PROMPT = (
    "Ты компактный и полезный личный помощник в Telegram. "
    "Отвечай по делу, структурированно и без воды. "
    "Отвечай на языке вопроса пользователя."
)


class AIClient:
    """Лёгкий асинхронный клиент для Gemini API и OpenAI-совместимых API без лишних SDK."""

    def __init__(self, settings: Settings, max_history: int = 8) -> None:
        self.settings = settings
        self.max_history = max_history
        self._history: dict[int, deque[dict[str, str]]] = defaultdict(
            lambda: deque(maxlen=max_history)
        )

    @property
    def is_configured(self) -> bool:
        return self.settings.ai_enabled

    @property
    def provider_label(self) -> str:
        return self.settings.ai_provider_label

    def clear_history(self, user_id: int) -> None:
        self._history.pop(user_id, None)

    async def ask(self, user_id: int, prompt: str) -> str:
        if not self.is_configured:
            return (
                "ИИ пока не подключён.\n\n"
                "Добавь в файл .env один из ключей и перезапусти бота:\n"
                "• GEMINI_API_KEY (бесплатно в Google AI Studio)\n"
                "• или OPENAI_API_KEY (OpenAI / Groq / OpenRouter / Ollama)"
            )

        history = self._history[user_id]
        if self.settings.gemini_api_key:
            answer = await self._ask_gemini(history, prompt)
        else:
            answer = await self._ask_openai(history, prompt)

        history.append({"role": "user", "content": prompt})
        history.append({"role": "assistant", "content": answer})
        return answer

    async def _ask_gemini(
        self,
        history: deque[dict[str, str]],
        prompt: str,
    ) -> str:
        model = self.settings.gemini_model
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent"
        )

        contents: list[dict] = []
        for item in history:
            role = "model" if item["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": item["content"]}]})
        contents.append({"role": "user", "parts": [{"text": prompt}]})

        payload = {
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": contents,
        }

        timeout = aiohttp.ClientTimeout(total=45)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                url,
                params={"key": self.settings.gemini_api_key},
                json=payload,
            ) as resp:
                data = await resp.json(content_type=None)
                if resp.status >= 400:
                    err_msg = (
                        data.get("error", {}).get("message")
                        if isinstance(data, dict)
                        else str(data)
                    )
                    raise RuntimeError(f"Gemini API ({resp.status}): {err_msg}")

        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError("Gemini не вернул ответ (пустой список candidates).")

        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(part.get("text", "") for part in parts).strip()
        if not text:
            raise RuntimeError("Gemini вернул пустой текст.")
        return text

    async def _ask_openai(
        self,
        history: deque[dict[str, str]],
        prompt: str,
    ) -> str:
        url = f"{self.settings.openai_base_url}/chat/completions"
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages.extend(history)
        messages.append({"role": "user", "content": prompt})

        headers = {
            "Authorization": f"Bearer {self.settings.openai_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.openai_model,
            "messages": messages,
        }

        timeout = aiohttp.ClientTimeout(total=45)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, headers=headers, json=payload) as resp:
                data = await resp.json(content_type=None)
                if resp.status >= 400:
                    err_msg = (
                        data.get("error", {}).get("message")
                        if isinstance(data, dict)
                        else str(data)
                    )
                    raise RuntimeError(f"AI API ({resp.status}): {err_msg}")

        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError("API не вернул ответ (пустой список choices).")

        text = choices[0].get("message", {}).get("content", "").strip()
        if not text:
            raise RuntimeError("API вернул пустой текст.")
        return text
