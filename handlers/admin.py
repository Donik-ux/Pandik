import asyncio
import html
import logging

from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import ADMIN_IDS
from database import (
    get_all_user_ids,
    get_order,
    get_orders_by_status,
    get_price_per_star,
    get_recent_orders,
    get_stats,
    search_orders,
    set_price_per_star,
    update_order_status,
)
from keyboards.admin_kb import (
    admin_panel_kb,
    broadcast_cancel_kb,
    broadcast_confirm_kb,
    order_actions_kb,
    price_cancel_kb,
    search_cancel_kb,
)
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


def _orders_text(orders, title: str) -> str:
    if not orders:
        return f"{title}\n\nЗаказов нет."
    lines = [f"{title}\n"]
    for o in orders:
        emoji = STATUS_EMOJI.get(o["status"], "❓")
        status = STATUS_TEXT.get(o["status"], o["status"])
        lines.append(
            f"{emoji} <code>#{o['order_id']}</code>  ⭐{o['stars_count']}  "
            f"{format_price(o['amount'])} сум  <i>({status})</i>\n"
            f"   🎯 {_esc(o['recipient_username'])}"
        )
    text = "\n".join(lines)
    return text[:4000] + "\n…" if len(text) > 4000 else text


async def _admin_home_text() -> str:
    s = await get_stats()
    price = await get_price_per_star()
    return (
        f"🛠 <b>Панель администратора</b>\n\n"
        f"💰 Цена за ⭐: <b>{format_price(price)} сум</b>\n\n"
        f"📦 Всего заказов:  <b>{s['total']}</b>\n"
        f"🔄 В обработке:    <b>{s['in_progress']}</b>  "
        f"<i>(🆕{s['new_orders']} ⏳{s['waiting']} 🔄{s['pending']})</i>\n"
        f"✅ Выполнено:      <b>{s['completed']}</b>\n"
        f"❌ Отклонено:      <b>{s['rejected']}</b>\n\n"
        f"📅 Сегодня заказов: <b>{s['today_orders']}</b>\n"
        f"💵 Продаж сегодня:  <b>{format_price(s['today_amount'])} сум</b>\n"
        f"💰 Всего продаж:    <b>{format_price(s['total_amount'])} сум</b>"
    )


# ──────────────────────────────────────────────
#  /admin — главная панель
# ──────────────────────────────────────────────

@router.message(Command("admin"))
async def cmd_admin(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        return
    text = await _admin_home_text()
    await message.answer(text, reply_markup=admin_panel_kb())


# ──────────────────────────────────────────────
#  Кнопки панели (ap:...)
# ──────────────────────────────────────────────

@router.callback_query(F.data.startswith("ap:"))
async def admin_panel_callback(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа.", show_alert=True)
        return

    action = callback.data.split(":", 1)[1]

    # ── Главная панель ──
    if action == "home":
        text = await _admin_home_text()
        await callback.message.edit_text(text, reply_markup=admin_panel_kb())

    # ── Статистика ──
    elif action == "stats":
        s = await get_stats()
        price = await get_price_per_star()
        await callback.message.edit_text(
            f"📊 <b>Статистика продаж</b>\n\n"
            f"💰 Текущая цена: <b>{format_price(price)} сум</b> / ⭐\n\n"
            f"📦 Всего заказов:      <b>{s['total']}</b>\n"
            f"✅ Выполнено:          <b>{s['completed']}</b>\n"
            f"❌ Отклонено:          <b>{s['rejected']}</b>\n"
            f"🔄 В обработке:        <b>{s['in_progress']}</b>\n"
            f"  ├ 🆕 Новые:          <b>{s['new_orders']}</b>\n"
            f"  ├ ⏳ Ждут чека:      <b>{s['waiting']}</b>\n"
            f"  └ 🔄 Проверяются:    <b>{s['pending']}</b>\n\n"
            f"📅 Сегодня заказов:    <b>{s['today_orders']}</b>\n"
            f"💵 Продаж сегодня:     <b>{format_price(s['today_amount'])} сум</b>\n"
            f"⭐ Всего звёзд продано: <b>{s['total_stars']}</b>\n"
            f"💰 Общая выручка:      <b>{format_price(s['total_amount'])} сум</b>",
            reply_markup=admin_panel_kb(),
        )

    # ── Изменить цену ──
    elif action == "price":
        price = await get_price_per_star()
        await state.set_state(AdminStates.waiting_new_price)
        await callback.message.edit_text(
            f"💰 <b>Изменение цены</b>\n\n"
            f"Текущая цена: <b>{format_price(price)} сум</b> за 1 ⭐\n\n"
            f"Введите новую цену в сумах (только число).\n"
            f"Например: <code>300</code>\n\n"
            f"Нажмите «Отмена» чтобы отменить.",
            reply_markup=price_cancel_kb(),
        )

    # ── Отмена изменения цены ──
    elif action == "price_cancel":
        await state.clear()
        text = await _admin_home_text()
        await callback.message.edit_text(text, reply_markup=admin_panel_kb())

    # ── Все заказы ──
    elif action == "orders":
        orders = await get_recent_orders(20)
        await callback.message.edit_text(
            _orders_text(orders, "📋 <b>Последние 20 заказов</b>"),
            reply_markup=admin_panel_kb(),
        )

    # ── Новые заказы ──
    elif action == "new_orders":
        orders = await get_orders_by_status("new", 20)
        await callback.message.edit_text(
            _orders_text(orders, "🆕 <b>Новые заказы</b>"),
            reply_markup=admin_panel_kb(),
        )

    # ── Ожидают чека ──
    elif action == "waiting":
        orders = await get_orders_by_status("waiting_receipt", 20)
        await callback.message.edit_text(
            _orders_text(orders, "⏳ <b>Ожидают чека</b>"),
            reply_markup=admin_panel_kb(),
        )

    # ── В обработке ──
    elif action == "pending":
        orders = await get_orders_by_status("pending", 20)
        await callback.message.edit_text(
            _orders_text(orders, "🔄 <b>Заказы в обработке</b>"),
            reply_markup=admin_panel_kb(),
        )

    # ── Выполненные ──
    elif action == "completed":
        orders = await get_orders_by_status("completed", 20)
        await callback.message.edit_text(
            _orders_text(orders, "✅ <b>Выполненные заказы</b>"),
            reply_markup=admin_panel_kb(),
        )

    # ── Отклонённые ──
    elif action == "rejected":
        orders = await get_orders_by_status("rejected", 20)
        await callback.message.edit_text(
            _orders_text(orders, "❌ <b>Отклонённые заказы</b>"),
            reply_markup=admin_panel_kb(),
        )

    # ── Пользователи ──
    elif action == "users":
        user_ids = await get_all_user_ids()
        await callback.message.edit_text(
            f"👥 <b>Пользователи</b>\n\n"
            f"Всего уникальных: <b>{len(user_ids)}</b>\n\n"
            f"ID: {', '.join(str(uid) for uid in user_ids[:50])}"
            + (" и другие..." if len(user_ids) > 50 else ""),
            reply_markup=admin_panel_kb(),
        )

    # ── Поиск заказа ──
    elif action == "search":
        await state.set_state(AdminStates.waiting_search_order)
        await callback.message.edit_text(
            "🔍 <b>Поиск заказа</b>\n\n"
            "Введите ID заказа (например <code>ORDER-1234</code>),\n"
            "юзернейм покупателя или получателя.\n\n"
            "Нажмите «Отмена» чтобы отменить.",
            reply_markup=search_cancel_kb(),
        )

    # ── Отмена поиска ──
    elif action == "search_cancel":
        await state.clear()
        text = await _admin_home_text()
        await callback.message.edit_text(text, reply_markup=admin_panel_kb())

    # ── Рассылка — запрос текста ──
    elif action == "broadcast":
        await state.set_state(AdminStates.waiting_broadcast)
        await callback.message.edit_text(
            "📢 <b>Рассылка</b>\n\n"
            "Введите текст сообщения.\n"
            "Поддерживается <b>жирный</b>, <i>курсив</i>, <code>код</code>.\n\n"
            "Нажмите «Отмена» чтобы отменить.",
            reply_markup=broadcast_cancel_kb(),
        )

    # ── Рассылка — отмена ──
    elif action == "broadcast_cancel":
        await state.clear()
        text = await _admin_home_text()
        await callback.message.edit_text(text, reply_markup=admin_panel_kb())

    # ── Рассылка — подтверждение ──
    elif action == "broadcast_confirm":
        data = await state.get_data()
        broadcast_text: str | None = data.get("broadcast_text")
        if not broadcast_text:
            await callback.answer("❌ Текст рассылки не найден.", show_alert=True)
            return
        await state.clear()

        user_ids = await get_all_user_ids()
        if not user_ids:
            await callback.message.edit_text(
                "👥 Нет пользователей для рассылки.",
                reply_markup=admin_panel_kb(),
            )
            return

        await callback.message.edit_text(
            f"📢 Начинаю рассылку для <b>{len(user_ids)}</b> пользователей..."
        )

        sent = 0
        failed = 0
        for uid in user_ids:
            try:
                await bot.send_message(chat_id=uid, text=broadcast_text)
                sent += 1
            except Exception:
                failed += 1
            await asyncio.sleep(0.05)

        await callback.message.edit_text(
            f"📢 <b>Рассылка завершена</b>\n\n"
            f"✅ Отправлено: <b>{sent}</b>\n"
            f"❌ Не доставлено: <b>{failed}</b>"
        )

    await callback.answer()


# ──────────────────────────────────────────────
#  Изменение цены — ввод нового значения
# ──────────────────────────────────────────────

@router.message(AdminStates.waiting_new_price)
async def new_price_received(message: Message, state: FSMContext) -> None:
    if not _is_admin(message.from_user.id):
        await state.clear()
        return

    if not message.text or not message.text.strip().isdigit():
        await message.answer(
            "❌ Введите корректное число. Например: <code>300</code>\n"
            "Для отмены нажмите кнопку выше."
        )
        return

    new_price = int(message.text.strip())
    if new_price < 1 or new_price > 100_000:
        await message.answer(
            "❌ Цена должна быть от 1 до 100 000 сум.\n"
            "Попробуйте ещё раз."
        )
        return

    old_price = await get_price_per_star()
    await set_price_per_star(new_price)
    await state.clear()

    await message.answer(
        f"✅ <b>Цена обновлена!</b>\n\n"
        f"Было: <b>{format_price(old_price)} сум</b> / ⭐\n"
        f"Стало: <b>{format_price(new_price)} сум</b> / ⭐\n\n"
        f"Новая цена применяется ко всем новым заказам.",
        reply_markup=admin_panel_kb(),
    )


# ──────────────────────────────────────────────
#  Поиск заказа — ввод запроса
# ──────────────────────────────────────────────

@router.message(AdminStates.waiting_search_order)
async def search_order_received(message: Message, state: FSMContext) -> None:
    if not _is_admin(message.from_user.id):
        await state.clear()
        return

    if not message.text or not message.text.strip():
        await message.answer("❌ Введите запрос для поиска.")
        return

    query = message.text.strip()
    await state.clear()

    orders = await search_orders(query)
    await message.answer(
        _orders_text(orders, f"🔍 <b>Результаты поиска:</b> <code>{_esc(query)}</code>"),
        reply_markup=admin_panel_kb(),
    )


# ──────────────────────────────────────────────
#  Рассылка — получение текста и подтверждение
# ──────────────────────────────────────────────

@router.message(AdminStates.waiting_broadcast)
async def broadcast_text_received(message: Message, state: FSMContext, bot: Bot) -> None:
    if not _is_admin(message.from_user.id):
        await state.clear()
        return

    if not message.text:
        await message.answer("❌ Отправьте текст сообщения.")
        return

    user_ids = await get_all_user_ids()
    await state.update_data(broadcast_text=message.text)

    await message.answer(
        f"📢 <b>Предпросмотр рассылки</b>\n\n"
        f"Получателей: <b>{len(user_ids)}</b>\n\n"
        f"─────────────────\n"
        f"{message.text}\n"
        f"─────────────────\n\n"
        f"Подтвердить отправку?",
        reply_markup=broadcast_confirm_kb(),
    )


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

    if isinstance(callback.message, Message):
        try:
            new_caption = (callback.message.caption or "") + "\n\n✅ <b>ПОДТВЕРЖДЁН</b>"
            if len(new_caption) > 1024:
                new_caption = new_caption[:1020] + "..."
            await callback.message.edit_caption(caption=new_caption, reply_markup=None)
        except Exception:
            log.exception("Не удалось обновить caption")

    await callback.answer("✅ Заказ подтверждён!")


# ──────────────────────────────────────────────
#  Отклонение заказа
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
#  /cancel для админа
# ──────────────────────────────────────────────

@router.message(AdminStates.waiting_reject_reason, Command("cancel"))
async def cancel_reject(message: Message, state: FSMContext) -> None:
    if not _is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer("✅ Отклонение отменено.")


# ──────────────────────────────────────────────
#  Причина отклонения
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
        await message.answer("❌ Произошла ошибка.")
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

    try:
        photo_chat_id    = data.get("photo_chat_id")
        photo_message_id = data.get("photo_message_id")
        orig_caption     = data.get("original_caption", "")
        if photo_chat_id and photo_message_id:
            new_caption = (orig_caption + f"\n\n❌ <b>ОТКЛОНЁН</b>\nПричина: {_esc(reason)}").strip()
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
        f"✅ Заказ <code>#{order_id}</code> отклонён.\nПричина: {_esc(reason)}"
    )


# ──────────────────────────────────────────────
#  /orders, /stats (старые команды)
# ──────────────────────────────────────────────

@router.message(Command("orders"))
async def cmd_orders(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        return
    orders = await get_recent_orders(20)
    await message.answer(_orders_text(orders, "📋 <b>Последние 20 заказов</b>"))


@router.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        return
    s = await get_stats()
    price = await get_price_per_star()
    await message.answer(
        f"📊 <b>Статистика продаж</b>\n\n"
        f"💰 Текущая цена: <b>{format_price(price)} сум</b> / ⭐\n\n"
        f"📦 Всего заказов:      <b>{s['total']}</b>\n"
        f"✅ Выполнено:          <b>{s['completed']}</b>\n"
        f"❌ Отклонено:          <b>{s['rejected']}</b>\n"
        f"🔄 В обработке:        <b>{s['in_progress']}</b>\n\n"
        f"📅 Сегодня заказов:    <b>{s['today_orders']}</b>\n"
        f"💵 Продаж сегодня:     <b>{format_price(s['today_amount'])} сум</b>\n"
        f"⭐ Всего звёзд продано: <b>{s['total_stars']}</b>\n"
        f"💰 Общая выручка:      <b>{format_price(s['total_amount'])} сум</b>"
    )
