# Личный помощник — Telegram-бот на aiogram 3

Модульный асинхронный Telegram-бот на Python (`aiogram 3` + `aiosqlite`). Работает на Windows, Linux и прямо на Android через Termux.

## Что умеет бот

- **✅ Трекер задач** — добавление, отметка выполненных прямо по клику на inline-кнопку, удаление и очистка готовых.
- **📝 Заметки** — пошаговое создание (заголовок + текст), просмотр, поиск по слову, удаление.
- **⏰ Напоминания** — разовые (`15м`, `2ч 30м`, `19:30`, `25.12 10:00`) и ежедневные (`каждый день 09:00`), кнопки быстрого выбора времени, сохранение в SQLite (не пропадают после перезапуска).
- **🤖 ИИ-помощник** — опциональный режим диалога с памятью контекста через Gemini API или любой OpenAI-совместимый API (OpenAI, Groq, OpenRouter, Ollama).
- **🌤 Погода** — текущая погода через бесплатный Open-Meteo API (работает сразу без API-ключей) с запоминанием города.
- **⚙️ Часовой пояс** — настраивается персонально для каждого пользователя.

## Структура проекта

```text
assistant_bot/
├── bot.py                     # Точка входа
├── requirements.txt           # Зависимости
├── .env.example               # Шаблон переменных окружения
├── scripts/
│   ├── termux_setup.sh        # Автоустановка и настройка .env в Termux (Android)
│   ├── termux_run.sh          # Запуск с wake-lock и автоперезапуском
│   └── termux_bg.sh           # Фоновый запуск в tmux на Android
├── app/
│   ├── config.py              # Загрузка настроек из .env
│   ├── database.py            # SQLite-хранилище (aiosqlite)
│   ├── keyboards.py           # Inline-клавиатуры
│   ├── states.py              # FSM-состояния
│   ├── handlers/              # Роутеры по модулям
│   │   ├── common.py          # Общие функции отрисовки экранов
│   │   ├── start.py           # /start, /menu, /help, /cancel
│   │   ├── tasks.py           # Задачи
│   │   ├── notes.py           # Заметки
│   │   ├── reminders.py       # Напоминания
│   │   └── tools.py           # ИИ, погода, часовой пояс
│   └── services/
│       ├── time_parser.py     # Парсер форматов времени
│       ├── scheduler.py       # Фоновый планировщик напоминаний
│       ├── ai_client.py       # Клиент Gemini / OpenAI API
│       └── weather.py         # Клиент Open-Meteo API
└── tests/
    └── test_core.py           # Юнит-тесты
```

## Хостинг на Android (Termux)

1. Установи **Termux** с [F-Droid](https://f-droid.org/packages/com.termux/) или [GitHub Releases](https://github.com/termux/termux-app/releases) (версия из Google Play устарела).
2. В настройках Android отключи оптимизацию батареи для Termux (**Батарея → Без ограничений**), чтобы система не убивала процесс в фоне.
3. Открой Termux и выполни:

```bash
pkg update -y && pkg install -y git
git clone https://github.com/nnnxgg/tg-assistant-bot.git
cd tg-assistant-bot
bash scripts/termux_setup.sh
```

Скрипт сам установит Python, `tmux`, зависимости и попросит вставить `BOT_TOKEN` в локальный `.env`.

4. Запусти бота в фоне (продолжит работать при свёрнутом Termux):

```bash
bash scripts/termux_bg.sh
```

Полезные команды в Termux:
- Посмотреть логи: `tmux attach -t assistant_bot` (выйти без остановки бота: `Ctrl+B`, затем `D`)
- Остановить бота: `tmux kill-session -t assistant_bot`
- Обновить код с GitHub: `git pull && tmux kill-session -t assistant_bot; bash scripts/termux_bg.sh`

## Локальный запуск на Windows (PowerShell)

1. Скопируй `.env.example` в `.env` и вставь свой `BOT_TOKEN` от [@BotFather](https://t.me/BotFather):

```powershell
cd C:\Users\Dimon\Desktop\PYTHON\assistant_bot
Copy-Item .env.example .env
```

2. Создай виртуальное окружение и установи зависимости:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

3. Запусти бота:

```powershell
python bot.py
```

## Запуск тестов

```powershell
python -m unittest discover -s tests -v
```
