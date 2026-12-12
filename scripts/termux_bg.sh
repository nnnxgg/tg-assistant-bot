#!/usr/bin/env bash
set -euo pipefail

SESSION="assistant_bot"
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if ! command -v tmux >/dev/null 2>&1; then
    echo "Устанавливаю tmux..."
    pkg install -y tmux
fi

if tmux has-session -t "$SESSION" 2>/dev/null; then
    echo "Бот уже запущен в tmux-сессии '$SESSION'."
    echo "Подключиться к логам:  tmux attach -t $SESSION"
    echo "Остановить бота:       tmux kill-session -t $SESSION"
    exit 0
fi

tmux new-session -d -s "$SESSION" "cd '$PROJECT_DIR' && bash scripts/termux_run.sh"
echo "Бот запущен в фоне (tmux-сессия '$SESSION')."
echo "Посмотреть логи:   tmux attach -t $SESSION   (выйти из логов: Ctrl+B, затем D)"
echo "Остановить бота:   tmux kill-session -t $SESSION"
