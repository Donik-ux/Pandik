from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

from config import STARS_AMOUNTS


def format_price(price: int) -> str:
    """12500  →  '12 500'"""
    return f"{price:,}".replace(",", "\u00a0")  # неразрывный пробел


def main_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⭐ Купить звёзды")],
            [KeyboardButton(text="💬 Отзывы")],
        ],
        resize_keyboard=True,
    )


def tariffs_kb(price_per_star: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    pair: list[InlineKeyboardButton] = []

    for stars in STARS_AMOUNTS:
        price = stars * price_per_star
        btn = InlineKeyboardButton(
            text=f"⭐ {stars} — {format_price(price)} сум",
            callback_data=f"tariff:{stars}",
        )
        pair.append(btn)
        if len(pair) == 2:
            rows.append(pair)
            pair = []

    if pair:           # нечётный последний элемент
        rows.append(pair)

    rows.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def paid_kb(order_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Я оплатил", callback_data=f"paid:{order_id}")],
            [InlineKeyboardButton(text="❌ Отменить заказ", callback_data=f"cancel_order:{order_id}")],
        ]
    )
