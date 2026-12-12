#!/usr/bin/env bash
set -u

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

if [ ! -f ".env" ]; then
    echo "Файл .env не найден. Сначала запусти: bash scripts/termux_setup.sh"
    exit 1
fi

# Не даём Android усыпить CPU, пока бот работает
if command -v termux-wake-lock >/dev/null 2>&1; then
    termux-wake-lock
fi

cleanup() {
    echo ""
    echo "Останавливаю бота..."
    if command -v termux-wake-unlock >/dev/null 2>&1; then
        termux-wake-unlock
    fi
    exit 0
}
trap cleanup INT TERM

while true; do
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] Запуск бота..."
    ./.venv/bin/python bot.py
    EXIT_CODE=$?
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] Бот завершился с кодом $EXIT_CODE. Перезапуск через 5 сек..."
    sleep 5
done
