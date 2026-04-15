import random
import aiosqlite

DB_PATH = "bot.db"
DEFAULT_PRICE_PER_STAR = 250  # сум (используется при первом запуске)


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id                 INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id           TEXT    UNIQUE NOT NULL,
                user_id            INTEGER NOT NULL,
                username           TEXT    NOT NULL,
                recipient_username TEXT    NOT NULL,
                stars_count        INTEGER NOT NULL,
                amount             INTEGER NOT NULL,
                receipt_photo      TEXT,
                status             TEXT    NOT NULL DEFAULT 'new',
                reject_reason      TEXT,
                created_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        # Установить цену по умолчанию если ещё не задана
        await db.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('price_per_star', ?)",
            (str(DEFAULT_PRICE_PER_STAR),),
        )
        await db.commit()


async def get_price_per_star() -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT value FROM settings WHERE key = 'price_per_star'")
        row = await cur.fetchone()
        return int(row[0]) if row else DEFAULT_PRICE_PER_STAR


async def set_price_per_star(price: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('price_per_star', ?)",
            (str(price),),
        )
        await db.commit()


def _generate_order_id() -> str:
    return f"ORDER-{random.randint(1000, 9999)}"


async def create_order(
    user_id: int,
    username: str,
    recipient_username: str,
    stars_count: int,
    amount: int,
) -> str:
    async with aiosqlite.connect(DB_PATH) as db:
        # Ensure uniqueness
        while True:
            order_id = _generate_order_id()
            cur = await db.execute(
                "SELECT id FROM orders WHERE order_id = ?", (order_id,)
            )
            if not await cur.fetchone():
                break

        await db.execute(
            """
            INSERT INTO orders
                (order_id, user_id, username, recipient_username, stars_count, amount, status)
            VALUES (?, ?, ?, ?, ?, ?, 'new')
            """,
            (order_id, user_id, username, recipient_username, stars_count, amount),
        )
        await db.commit()
    return order_id


async def get_order(order_id: str) -> aiosqlite.Row | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM orders WHERE order_id = ?", (order_id,)
        )
        return await cur.fetchone()


async def update_order_status(order_id: str, status: str, **kwargs) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        if "receipt_photo" in kwargs:
            await db.execute(
                "UPDATE orders SET status = ?, receipt_photo = ? WHERE order_id = ?",
                (status, kwargs["receipt_photo"], order_id),
            )
        elif "reject_reason" in kwargs:
            await db.execute(
                "UPDATE orders SET status = ?, reject_reason = ? WHERE order_id = ?",
                (status, kwargs["reject_reason"], order_id),
            )
        else:
            await db.execute(
                "UPDATE orders SET status = ? WHERE order_id = ?",
                (status, order_id),
            )
        await db.commit()


async def get_orders_by_status(status: str, limit: int = 20) -> list[aiosqlite.Row]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM orders WHERE status = ? ORDER BY created_at DESC LIMIT ?",
            (status, limit),
        )
        return await cur.fetchall()


async def get_all_user_ids() -> list[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT DISTINCT user_id FROM orders")
        rows = await cur.fetchall()
        return [r[0] for r in rows]


async def get_recent_orders(limit: int = 20) -> list[aiosqlite.Row]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM orders ORDER BY created_at DESC LIMIT ?", (limit,)
        )
        return await cur.fetchall()


async def get_stats() -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async def _count(where: str = "") -> int:
            sql = "SELECT COUNT(*) FROM orders"
            if where:
                sql += f" WHERE {where}"
            cur = await db.execute(sql)
            return (await cur.fetchone())[0]

        total        = await _count()
        completed    = await _count("status = 'completed'")
        rejected     = await _count("status = 'rejected'")
        in_progress  = await _count("status IN ('new', 'waiting_receipt', 'pending')")
        new_orders   = await _count("status = 'new'")
        waiting      = await _count("status = 'waiting_receipt'")
        pending      = await _count("status = 'pending'")

        cur = await db.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM orders WHERE status = 'completed'"
        )
        total_amount = (await cur.fetchone())[0]

        cur = await db.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM orders "
            "WHERE status = 'completed' AND DATE(created_at) = DATE('now', 'localtime')"
        )
        today_amount = (await cur.fetchone())[0]

        cur = await db.execute(
            "SELECT COUNT(*) FROM orders WHERE DATE(created_at) = DATE('now', 'localtime')"
        )
        today_orders = (await cur.fetchone())[0]

        cur = await db.execute(
            "SELECT COALESCE(SUM(stars_count), 0) FROM orders WHERE status = 'completed'"
        )
        total_stars = (await cur.fetchone())[0]

    return {
        "total":        total,
        "completed":    completed,
        "rejected":     rejected,
        "in_progress":  in_progress,
        "new_orders":   new_orders,
        "waiting":      waiting,
        "pending":      pending,
        "total_amount": total_amount,
        "today_amount": today_amount,
        "today_orders": today_orders,
        "total_stars":  total_stars,
    }


async def search_orders(query: str) -> list[aiosqlite.Row]:
    """Поиск заказа по order_id или username/recipient_username."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT * FROM orders
            WHERE order_id LIKE ?
               OR username LIKE ?
               OR recipient_username LIKE ?
            ORDER BY created_at DESC
            LIMIT 10
            """,
            (f"%{query}%", f"%{query}%", f"%{query}%"),
        )
        return await cur.fetchall()
