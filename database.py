import random
import aiosqlite

DB_PATH = "bot.db"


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

        cur = await db.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM orders WHERE status = 'completed'"
        )
        total_amount = (await cur.fetchone())[0]

    return {
        "total":       total,
        "completed":   completed,
        "rejected":    rejected,
        "in_progress": in_progress,
        "total_amount": total_amount,
    }
