#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

echo "=== Настройка Telegram-бота для Android (Termux) ==="

echo "[1/4] Обновление пакетов Termux..."
pkg update -y
pkg install -y python git tmux

# Ставим готовые бинарные пакеты Termux, если они есть в репозитории,
# чтобы не компилировать Rust/C на телефоне.
pkg install -y python-pydantic python-pydantic-core python-aiohttp 2>/dev/null || true

echo "[2/4] Создание виртуального окружения (.venv)..."
python -m venv --system-site-packages .venv

echo "[3/4] Установка Python-зависимостей..."
if ! ./.venv/bin/pip install --upgrade pip -r requirements.txt; then
    echo "Не удалось поставить готовые колёса — устанавливаю компилятор (rust/clang) и повторяю..."
    pkg install -y rust binutils clang libffi openssl
    CARGO_BUILD_TARGET="$(rustc -vV | awk '/host:/ {print $2}')" \
        ./.venv/bin/pip install -r requirements.txt
fi

echo "[4/4] Настройка .env..."
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo ""
    read -r -p "Вставь BOT_TOKEN от @BotFather: " BOT_TOKEN_INPUT
    if [ -n "$BOT_TOKEN_INPUT" ]; then
        python - "$BOT_TOKEN_INPUT" <<'PY'
import sys
from pathlib import Path

token = sys.argv[1].strip()
env_path = Path(".env")
text = env_path.read_text(encoding="utf-8")
text = text.replace("BOT_TOKEN=your_telegram_bot_token_here", f"BOT_TOKEN={token}", 1)
env_path.write_text(text, encoding="utf-8")
PY
    fi

    read -r -p "GEMINI_API_KEY (опционально, Enter чтобы пропустить): " GEMINI_INPUT
    if [ -n "$GEMINI_INPUT" ]; then
        python - "$GEMINI_INPUT" <<'PY'
import sys
from pathlib import Path

key = sys.argv[1].strip()
env_path = Path(".env")
text = env_path.read_text(encoding="utf-8")
text = text.replace("GEMINI_API_KEY=", f"GEMINI_API_KEY={key}", 1)
env_path.write_text(text, encoding="utf-8")
PY
    fi
    chmod 600 .env
    echo "Файл .env создан (права 600)."
else
    echo "Файл .env уже существует — оставил без изменений."
fi

chmod +x scripts/termux_setup.sh scripts/termux_run.sh scripts/termux_bg.sh

echo ""
echo "=== Готово! ==="
echo "Запуск в текущем окне:  bash scripts/termux_run.sh"
echo "Запуск в фоне (tmux):   bash scripts/termux_bg.sh"
