from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def order_actions_kb(order_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"confirm:{order_id}"),
                InlineKeyboardButton(text="❌ Отклонить",   callback_data=f"reject:{order_id}"),
            ]
        ]
    )


def admin_panel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 Статистика",     callback_data="ap:stats"),
                InlineKeyboardButton(text="📋 Все заказы",     callback_data="ap:orders"),
            ],
            [
                InlineKeyboardButton(text="🔄 В обработке",    callback_data="ap:pending"),
                InlineKeyboardButton(text="✅ Выполненные",    callback_data="ap:completed"),
            ],
            [
                InlineKeyboardButton(text="❌ Отклонённые",    callback_data="ap:rejected"),
                InlineKeyboardButton(text="👥 Пользователи",   callback_data="ap:users"),
            ],
            [
                InlineKeyboardButton(text="📢 Рассылка",       callback_data="ap:broadcast"),
            ],
        ]
    )


def broadcast_cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="ap:broadcast_cancel")]
        ]
    )
