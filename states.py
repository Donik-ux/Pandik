from aiogram.fsm.state import State, StatesGroup


class UserStates(StatesGroup):
    waiting_recipient = State()   # ожидание юзернейма получателя
    waiting_receipt   = State()   # ожидание скриншота чека


class AdminStates(StatesGroup):
    waiting_reject_reason = State()  # ожидание причины отклонения
    waiting_broadcast     = State()  # ожидание текста рассылки
