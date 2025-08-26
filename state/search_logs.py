from aiogram.fsm.state import State, StatesGroup

class SearchLogsState(StatesGroup):
    waiting_for_callsign = State()