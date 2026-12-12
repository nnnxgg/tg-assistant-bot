from aiogram.fsm.state import State, StatesGroup


class TaskStates(StatesGroup):
    waiting_title = State()


class NoteStates(StatesGroup):
    waiting_title = State()
    waiting_content = State()
    waiting_search = State()


class ReminderStates(StatesGroup):
    waiting_text = State()
    waiting_time = State()


class ToolsStates(StatesGroup):
    ai_chat = State()
    waiting_city = State()
    waiting_timezone = State()
