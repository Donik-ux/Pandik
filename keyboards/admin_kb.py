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
                InlineKeyboardButton(text="📊 Статистика",      callback_data="ap:stats"),
                InlineKeyboardButton(text="💰 Изменить цену",   callback_data="ap:price"),
            ],
            [
                InlineKeyboardButton(text="🆕 Новые заказы",    callback_data="ap:new_orders"),
                InlineKeyboardButton(text="⏳ Ожидают чека",    callback_data="ap:waiting"),
            ],
            [
                InlineKeyboardButton(text="🔄 В обработке",     callback_data="ap:pending"),
                InlineKeyboardButton(text="✅ Выполненные",     callback_data="ap:completed"),
            ],
            [
                InlineKeyboardButton(text="❌ Отклонённые",     callback_data="ap:rejected"),
                InlineKeyboardButton(text="📋 Все заказы",      callback_data="ap:orders"),
            ],
            [
                InlineKeyboardButton(text="🔍 Найти заказ",     callback_data="ap:search"),
                InlineKeyboardButton(text="👥 Пользователи",    callback_data="ap:users"),
            ],
            [
                InlineKeyboardButton(text="📢 Рассылка",        callback_data="ap:broadcast"),
            ],
        ]
    )


def broadcast_cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="ap:broadcast_cancel")]
        ]
    )


def price_cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="ap:price_cancel")]
        ]
    )


def search_cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="ap:search_cancel")]
        ]
    )


def broadcast_confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Отправить",  callback_data="ap:broadcast_confirm"),
                InlineKeyboardButton(text="❌ Отмена",     callback_data="ap:broadcast_cancel"),
            ]
        ]
    )
