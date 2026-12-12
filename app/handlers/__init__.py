from aiogram import Router

from app.handlers import notes, reminders, start, tasks, tools


def build_root_router() -> Router:
    root = Router(name="root")
    root.include_routers(
        start.router,
        tasks.router,
        notes.router,
        reminders.router,
        tools.router,
    )
    return root
