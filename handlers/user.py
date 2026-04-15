import html
import logging

from aiogram import Router, F, Bot
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InaccessibleMessage,
    Message,
)

from config import ADMIN_IDS, CARD_NUMBER, STARS_AMOUNTS
from database import create_order, get_order, get_price_per_star, update_order_status
from keyboards.admin_kb import order_actions_kb
from keyboards.user_kb import format_price, main_menu_kb, paid_kb, tariffs_kb
from states import UserStates

log = logging.getLogger(__name__)
router = Router()


def _esc(text: str | None) -> str:
    """HTML-экранирование пользовательского ввода для безопасной вставки в parse_mode=HTML."""
    return html.escape(text or "", quote=False)


# ──────────────────────────────────────────────
#  /start
# ──────────────────────────────────────────────

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    price = await get_price_per_star()
    await message.answer(
        "👋 <b>Добро пожаловать в магазин Telegram Stars!</b>\n\n"
        "⭐ Здесь вы можете купить звёзды для себя или в подарок.\n"
        f"💰 Цена: <b>{format_price(price)} сум</b> за 1 звезду\n\n"
        "Нажмите кнопку ниже, чтобы начать покупку 👇",
        reply_markup=main_menu_kb(),
    )


# ──────────────────────────────────────────────
#  /cancel — отмена текущей операции
# ──────────────────────────────────────────────

@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    current = await state.get_state()
    await state.clear()
    if current:
        await message.answer(
            "✅ Текущая операция отменена.",
            reply_markup=main_menu_kb(),
        )
    else:
        await message.answer(
            "ℹ️ Нет активных операций.",
            reply_markup=main_menu_kb(),
        )


# ──────────────────────────────────────────────
#  Выбор тарифа
# ──────────────────────────────────────────────

@router.message(F.text == "💬 Отзывы")
async def reviews(message: Message) -> None:
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    await message.answer(
        "💬 <b>Отзывы наших покупателей</b>\n\n"
        "Читайте реальные отзывы в нашем канале 👇",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="💬 Канал с отзывами", url="https://t.me/+VXhKUeJkHto4YjNi")
        ]]),
    )


@router.message(F.text == "⭐ Купить звёзды")
async def buy_stars(message: Message, state: FSMContext) -> None:
    await state.clear()
    price = await get_price_per_star()
    await message.answer(
        "⭐ <b>Выберите количество звёзд:</b>\n\n"
        f"💰 Цена: <b>{format_price(price)} сум</b> за 1 звезду",
        reply_markup=tariffs_kb(price),
    )


@router.callback_query(F.data == "cancel")
async def callback_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text("❌ Покупка отменена.")
        except Exception:
            pass
    await callback.answer("Отменено")


@router.callback_query(F.data.startswith("tariff:"))
async def tariff_selected(callback: CallbackQuery, state: FSMContext) -> None:
    try:
        _, stars_str = callback.data.split(":", 1)
        stars = int(stars_str)
    except ValueError:
        await callback.answer("❌ Некорректные данные.", show_alert=True)
        return

    if stars not in STARS_AMOUNTS:
        await callback.answer("❌ Тариф не найден.", show_alert=True)
        return

    # Берём актуальную цену из БД (защита от устаревших кнопок)
    price_per_star = await get_price_per_star()
    price = stars * price_per_star

    await state.set_state(UserStates.waiting_recipient)
    await state.update_data(stars=stars, price=price)

    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(
                f"⭐ Выбрано: <b>{stars} звёзд</b> — <b>{format_price(price)} сум</b>\n\n"
                "👤 Введите юзернейм получателя звёзд:\n"
                "<i>Например: @username</i>\n\n"
                "Для отмены введите /cancel",
            )
        except Exception:
            await callback.message.answer(
                f"⭐ Выбрано: <b>{stars} звёзд</b> — <b>{format_price(price)} сум</b>\n\n"
                "👤 Введите юзернейм получателя звёзд:"
            )
    await callback.answer()


# ──────────────────────────────────────────────
#  Ввод получателя
# ──────────────────────────────────────────────

@router.message(UserStates.waiting_recipient)
async def recipient_entered(message: Message, state: FSMContext) -> None:
    text = message.text.strip() if message.text else ""

    if not text:
        await message.answer("❌ Пожалуйста, введите юзернейм получателя.")
        return

    if not text.startswith("@"):
        text = "@" + text

    clean = text[1:]
    if len(clean) < 5 or len(clean) > 32 or not all(c.isalnum() or c == "_" for c in clean):
        await message.answer(
            "❌ <b>Некорректный юзернейм.</b>\n\n"
            "Юзернейм должен:\n"
            "• начинаться с @\n"
            "• содержать от 5 до 32 символов\n"
            "• состоять из букв (a–z), цифр и символа _\n\n"
            "Попробуйте ещё раз или введите /cancel"
        )
        return

    data = await state.get_data()
    stars: int | None = data.get("stars")
    price: int | None = data.get("price")

    if stars is None or price is None:
        await message.answer(
            "❌ Произошла ошибка. Начните заново — /start",
            reply_markup=main_menu_kb(),
        )
        await state.clear()
        return

    user_id = message.from_user.id
    username = message.from_user.username or str(user_id)

    order_id = await create_order(user_id, username, text, stars, price)
    await state.clear()

    await message.answer(
        f"📦 <b>Детали заказа</b>\n\n"
        f"🆔 Заказ: <code>#{order_id}</code>\n"
        f"⭐ Звёзды: <b>{stars} шт</b>\n"
        f"👤 Получатель: <b>{_esc(text)}</b>\n"
        f"💰 К оплате: <b>{format_price(price)} сум</b>\n\n"
        f"💳 <b>Реквизиты для оплаты:</b>\n"
        f"<code>{_esc(CARD_NUMBER)}</code>\n\n"
        f"После перевода нажмите кнопку <b>«✅ Я оплатил»</b> 👇",
        reply_markup=paid_kb(order_id),
    )


# ──────────────────────────────────────────────
#  Кнопка «Я оплатил»
# ──────────────────────────────────────────────

@router.callback_query(F.data.startswith("paid:"))
async def paid_pressed(callback: CallbackQuery, state: FSMContext) -> None:
    order_id = callback.data.split(":", 1)[1]
    order = await get_order(order_id)

    if not order or order["user_id"] != callback.from_user.id:
        await callback.answer("❌ Заказ не найден.", show_alert=True)
        return

    if order["status"] != "new":
        await callback.answer(
            "ℹ️ Этот заказ уже находится в обработке или завершён.",
            show_alert=True,
        )
        return

    await update_order_status(order_id, "waiting_receipt")
    await state.set_state(UserStates.waiting_receipt)
    await state.update_data(order_id=order_id)

    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(
                f"📎 Заказ <code>#{order_id}</code>\n\n"
                f"Отправьте <b>скриншот чека</b> оплаты 👇\n\n"
                f"Для отмены введите /cancel",
            )
        except Exception:
            pass
    await callback.answer()


# ──────────────────────────────────────────────
#  Кнопка «Отменить заказ»
# ──────────────────────────────────────────────

@router.callback_query(F.data.startswith("cancel_order:"))
async def cancel_order_pressed(callback: CallbackQuery, state: FSMContext) -> None:
    order_id = callback.data.split(":", 1)[1]
    order = await get_order(order_id)

    if not order or order["user_id"] != callback.from_user.id:
        await callback.answer("❌ Заказ не найден.", show_alert=True)
        return

    if order["status"] not in ("new", "waiting_receipt"):
        await callback.answer("ℹ️ Этот заказ уже нельзя отменить.", show_alert=True)
        return

    await update_order_status(order_id, "rejected", reject_reason="Отменён пользователем")
    await state.clear()

    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(f"❌ Заказ <code>#{order_id}</code> отменён.")
        except Exception:
            pass
    await callback.answer("Отменено")


# ──────────────────────────────────────────────
#  Получение чека (фото)
# ──────────────────────────────────────────────

@router.message(UserStates.waiting_receipt, F.photo)
async def receipt_received(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    order_id: str | None = data.get("order_id")

    if not order_id:
        await message.answer(
            "❌ Произошла ошибка. Пожалуйста, начните заново — /start",
            reply_markup=main_menu_kb(),
        )
        await state.clear()
        return

    order = await get_order(order_id)
    if not order:
        await message.answer(
            "❌ Заказ не найден. Пожалуйста, начните заново — /start",
            reply_markup=main_menu_kb(),
        )
        await state.clear()
        return

    file_id = message.photo[-1].file_id
    await update_order_status(order_id, "pending", receipt_photo=file_id)
    await state.clear()

    # Ответ пользователю
    await message.answer(
        f"⏳ Заказ <b>#{order_id}</b> обрабатывается...\n"
        f"🔄 Ожидайте подтверждения администратора.",
        reply_markup=main_menu_kb(),
    )

    # Уведомление администратору
    buyer = (
        f"@{_esc(message.from_user.username)}"
        if message.from_user.username
        else f"ID {message.from_user.id}"
    )
    full_name = _esc(message.from_user.full_name)
    caption = (
        f"🆕 <b>Новый заказ #{order_id}</b>\n\n"
        f"👤 Покупатель: {buyer} ({message.from_user.id})\n"
        f"📝 Имя: {full_name}\n"
        f"🎯 Получатель: <b>{_esc(order['recipient_username'])}</b>\n"
        f"⭐ Количество: <b>{order['stars_count']} звёзд</b>\n"
        f"💰 Сумма: <b>{format_price(order['amount'])} сум</b>"
    )
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_photo(
                chat_id=admin_id,
                photo=file_id,
                caption=caption,
                reply_markup=order_actions_kb(order_id),
            )
        except Exception:
            log.exception("Не удалось отправить уведомление администратору %s", admin_id)


@router.message(UserStates.waiting_receipt)
async def receipt_not_photo(message: Message) -> None:
    await message.answer(
        "📎 Пожалуйста, отправьте <b>фото</b> скриншота чека оплаты.\n"
        "Для отмены введите /cancel"
    )
