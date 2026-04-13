import html
import logging

from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InaccessibleMessage, Message

from config import ADMIN_IDS
from database import get_order, get_recent_orders, get_stats, update_order_status
from keyboards.user_kb import format_price
from states import AdminStates

log = logging.getLogger(__name__)
router = Router()

STATUS_EMOJI: dict[str, str] = {
    "new":             "🆕",
    "waiting_receipt": "⏳",
    "pending":         "🔄",
    "completed":       "✅",
    "rejected":        "❌",
}

STATUS_TEXT: dict[str, str] = {
    "new":             "новый",
    "waiting_receipt": "ожидает чека",
    "pending":         "в обработке",
    "completed":       "выполнен",
    "rejected":        "отклонён",
}


def _is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def _esc(text: str | None) -> str:
    return html.escape(text or "", quote=False)


# ──────────────────────────────────────────────
#  Подтверждение заказа
# ──────────────────────────────────────────────

@router.callback_query(F.data.startswith("confirm:"))
async def confirm_order(callback: CallbackQuery, bot: Bot) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа.", show_alert=True)
        return

    order_id = callback.data.split(":", 1)[1]
    order = await get_order(order_id)

    if not order:
        await callback.answer("❌ Заказ не найден.", show_alert=True)
        return
    if order["status"] != "pending":
        await callback.answer("ℹ️ Заказ уже обработан.", show_alert=True)
        return

    await update_order_status(order_id, "completed")

    # Уведомить покупателя
    try:
        await bot.send_message(
            chat_id=order["user_id"],
            text=(
                f"✅ <b>Заказ #{order_id} выполнен!</b>\n\n"
                f"⭐ Звёзды успешно отправлены на {_esc(order['recipient_username'])}.\n"
                f"Спасибо за покупку! 🎉"
            ),
        )
    except Exception:
        log.exception("Не удалось отправить уведомление покупателю %s", order["user_id"])

    # Обновить сообщение с заказом — убрать кнопки, добавить статус
    if isinstance(callback.message, Message):
        try:
            new_caption = (callback.message.caption or "") + "\n\n✅ <b>ПОДТВЕРЖДЁН</b>"
            # Caption limit = 1024 chars
            if len(new_caption) > 1024:
                new_caption = new_caption[:1020] + "..."
            await callback.message.edit_caption(caption=new_caption, reply_markup=None)
        except Exception:
            log.exception("Не удалось обновить caption сообщения администратора")

    await callback.answer("✅ Заказ подтверждён!")


# ──────────────────────────────────────────────
#  Отклонение заказа — запрос причины
# ──────────────────────────────────────────────

@router.callback_query(F.data.startswith("reject:"))
async def reject_order(callback: CallbackQuery, state: FSMContext) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа.", show_alert=True)
        return

    order_id = callback.data.split(":", 1)[1]
    order = await get_order(order_id)

    if not order:
        await callback.answer("❌ Заказ не найден.", show_alert=True)
        return
    if order["status"] != "pending":
        await callback.answer("ℹ️ Заказ уже обработан.", show_alert=True)
        return

    if not isinstance(callback.message, Message):
        await callback.answer("❌ Сообщение недоступно.", show_alert=True)
        return

    await state.set_state(AdminStates.waiting_reject_reason)
    await state.update_data(
        order_id=order_id,
        photo_chat_id=callback.message.chat.id,
        photo_message_id=callback.message.message_id,
        original_caption=callback.message.caption or "",
    )

    await callback.message.answer(
        f"❌ Отклонение заказа <code>#{order_id}</code>\n\n"
        f"✏️ Введите причину отклонения:\n"
        f"(или /cancel для отмены)"
    )
    await callback.answer()


# ──────────────────────────────────────────────
#  /cancel для админа в состоянии отклонения
# ──────────────────────────────────────────────

@router.message(AdminStates.waiting_reject_reason, Command("cancel"))
async def cancel_reject(message: Message, state: FSMContext) -> None:
    if not _is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer("✅ Отклонение отменено. Заказ остаётся в обработке.")


# ──────────────────────────────────────────────
#  Получение причины отклонения
# ──────────────────────────────────────────────

@router.message(AdminStates.waiting_reject_reason)
async def reject_reason_received(message: Message, state: FSMContext, bot: Bot) -> None:
    if not _is_admin(message.from_user.id):
        await state.clear()
        return

    if not message.text:
        await message.answer("❌ Причина должна быть текстом. Попробуйте ещё раз или /cancel")
        return

    data = await state.get_data()
    order_id: str | None = data.get("order_id")

    if not order_id:
        await message.answer("❌ Произошла ошибка. Попробуйте снова.")
        await state.clear()
        return

    reason = message.text.strip()
    if not reason:
        await message.answer("❌ Причина не может быть пустой.")
        return

    order = await get_order(order_id)
    if not order:
        await message.answer("❌ Заказ не найден.")
        await state.clear()
        return

    await update_order_status(order_id, "rejected", reject_reason=reason)
    await state.clear()

    # Уведомить покупателя
    try:
        await bot.send_message(
            chat_id=order["user_id"],
            text=(
                f"❌ <b>Заказ #{order_id} отклонён.</b>\n\n"
                f"Причина: {_esc(reason)}\n\n"
                f"Если у вас есть вопросы — обратитесь к администратору."
            ),
        )
    except Exception:
        log.exception("Не удалось отправить уведомление покупателю %s", order["user_id"])

    # Обновить оригинальное сообщение с фото — убрать кнопки, добавить статус
    try:
        photo_chat_id    = data.get("photo_chat_id")
        photo_message_id = data.get("photo_message_id")
        orig_caption     = data.get("original_caption", "")
        if photo_chat_id and photo_message_id:
            new_caption = (
                orig_caption + f"\n\n❌ <b>ОТКЛОНЁН</b>\nПричина: {_esc(reason)}"
            ).strip()
            if len(new_caption) > 1024:
                new_caption = new_caption[:1020] + "..."
            await bot.edit_message_caption(
                chat_id=photo_chat_id,
                message_id=photo_message_id,
                caption=new_caption,
                reply_markup=None,
            )
    except Exception:
        log.exception("Не удалось обновить caption")

    await message.answer(
        f"✅ Заказ <code>#{order_id}</code> отклонён.\n"
        f"Причина: {_esc(reason)}"
    )


# ──────────────────────────────────────────────
#  /orders — последние 20 заказов
# ──────────────────────────────────────────────

@router.message(Command("orders"))
async def cmd_orders(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        return

    orders = await get_recent_orders(20)

    if not orders:
        await message.answer("📋 Заказов пока нет.")
        return

    lines = ["📋 <b>Последние 20 заказов:</b>\n"]
    for order in orders:
        emoji = STATUS_EMOJI.get(order["status"], "❓")
        status = STATUS_TEXT.get(order["status"], order["status"])
        lines.append(
            f"{emoji} <code>#{order['order_id']}</code>  "
            f"⭐{order['stars_count']}  "
            f"{format_price(order['amount'])} сум  "
            f"<i>({status})</i>\n"
            f"   🎯 {_esc(order['recipient_username'])}"
        )

    text = "\n".join(lines)
    if len(text) > 4000:
        text = text[:4000] + "\n…"

    await message.answer(text)


# ──────────────────────────────────────────────
#  /stats — статистика
# ──────────────────────────────────────────────

@router.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        return

    s = await get_stats()

    await message.answer(
        f"📊 <b>Статистика продаж</b>\n\n"
        f"📦 Всего заказов:    <b>{s['total']}</b>\n"
        f"✅ Выполнено:        <b>{s['completed']}</b>\n"
        f"❌ Отклонено:        <b>{s['rejected']}</b>\n"
        f"🔄 В обработке:      <b>{s['in_progress']}</b>\n\n"
        f"💰 Сумма продаж:     <b>{format_price(s['total_amount'])} сум</b>"
    )


# ──────────────────────────────────────────────
#  /admin_help — список команд для админа
# ──────────────────────────────────────────────

@router.message(Command("admin_help"))
async def cmd_admin_help(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        return
    await message.answer(
        "🛠 <b>Команды администратора:</b>\n\n"
        "/orders — последние 20 заказов\n"
        "/stats — статистика продаж\n"
        "/admin_help — это сообщение"
    )
