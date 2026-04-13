import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault

from config import ADMIN_IDS, BOT_TOKEN
from database import init_db
from handlers.admin import router as admin_router
from handlers.user import router as user_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


async def set_commands(bot: Bot) -> None:
    user_cmds = [
        BotCommand(command="start",  description="🚀 Запустить бота"),
        BotCommand(command="cancel", description="❌ Отменить операцию"),
    ]
    admin_cmds = user_cmds + [
        BotCommand(command="orders",     description="📋 Последние заказы"),
        BotCommand(command="stats",      description="📊 Статистика продаж"),
        BotCommand(command="admin_help", description="🛠 Команды админа"),
    ]
    await bot.set_my_commands(user_cmds, scope=BotCommandScopeDefault())
    for admin_id in ADMIN_IDS:
        try:
            await bot.set_my_commands(admin_cmds, scope=BotCommandScopeChat(chat_id=admin_id))
        except Exception:
            log.warning("Не удалось установить команды для админа %s (возможно, ещё не запускал бота)", admin_id)


async def on_startup(bot: Bot) -> None:
    await init_db()
    await set_commands(bot)
    me = await bot.get_me()
    log.info("Бот @%s запущен. Ожидание обновлений…", me.username)


async def main() -> None:
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    dp = Dispatcher(storage=MemoryStorage())
    dp.startup.register(on_startup)

    # Роутер администратора регистрируем первым, чтобы его колбэки
    # обрабатывались раньше пользовательских.
    dp.include_router(admin_router)
    dp.include_router(user_router)

    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        log.info("Бот остановлен")
