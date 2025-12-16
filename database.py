import aiosqlite
from datetime import datetime, date, timedelta
from typing import Optional
from config import DATABASE_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    telegram_id INTEGER UNIQUE NOT NULL,
    username TEXT,
    mission_statement TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS commits (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    score REAL,
    evaluation TEXT,
    committed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS daily_scores (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    date DATE NOT NULL,
    final_score REAL NOT NULL,
    UNIQUE(user_id, date),
    FOREIGN KEY (user_id) REFERENCES users(id)
);
"""


async def init_db():
    """Initialize the database with schema."""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()


async def get_db():
    """Get a database connection."""
    return await aiosqlite.connect(DATABASE_PATH)


# User operations
async def add_user(telegram_id: int, username: Optional[str] = None) -> int:
    """Add a new user or get existing user ID."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        # Try to get existing user
        cursor = await db.execute(
            "SELECT id FROM users WHERE telegram_id = ?", (telegram_id,)
        )
        row = await cursor.fetchone()
        if row:
            return row[0]

        # Create new user
        cursor = await db.execute(
            "INSERT INTO users (telegram_id, username) VALUES (?, ?)",
            (telegram_id, username),
        )
        await db.commit()
        return cursor.lastrowid


async def get_user(telegram_id: int) -> Optional[dict]:
    """Get user by Telegram ID."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
        )
        row = await cursor.fetchone()
        if row:
            return dict(row)
        return None


async def update_mission(telegram_id: int, mission: str) -> bool:
    """Update user's mission statement."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            "UPDATE users SET mission_statement = ? WHERE telegram_id = ?",
            (mission, telegram_id),
        )
        await db.commit()
        return cursor.rowcount > 0


# Commit operations
async def add_commit(
    user_id: int, content: str, score: float, evaluation: str
) -> int:
    """Add a new commit with score."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO commits (user_id, content, score, evaluation) VALUES (?, ?, ?, ?)",
            (user_id, content, score, evaluation),
        )
        await db.commit()
        return cursor.lastrowid


async def get_recent_commits(user_id: int, days: int = 7) -> list[dict]:
    """Get user's commits from the last N days."""
    since = (date.today() - timedelta(days=days)).isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT * FROM commits
            WHERE user_id = ? AND date(committed_at) >= ?
            ORDER BY id DESC
            """,
            (user_id, since),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def get_today_commits(user_id: int) -> list[dict]:
    """Get user's commits from today."""
    today = date.today().isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT * FROM commits
            WHERE user_id = ? AND date(committed_at) = ?
            ORDER BY id DESC
            """,
            (user_id, today),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


# Daily score operations
async def save_daily_score(user_id: int, score_date: date, score: float):
    """Save or update daily finalized score."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            """
            INSERT INTO daily_scores (user_id, date, final_score)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, date) DO UPDATE SET final_score = ?
            """,
            (user_id, score_date.isoformat(), score, score),
        )
        await db.commit()


async def get_weekly_scores() -> list[dict]:
    """Get aggregated scores for all users over the past week."""
    week_ago = (date.today() - timedelta(days=7)).isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT u.telegram_id, u.username,
                   SUM(ds.final_score) as total_score,
                   COUNT(ds.id) as days_active,
                   AVG(ds.final_score) as avg_score
            FROM users u
            LEFT JOIN daily_scores ds ON u.id = ds.user_id AND ds.date >= ?
            GROUP BY u.id
            HAVING total_score IS NOT NULL
            ORDER BY total_score DESC
            """,
            (week_ago,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def get_all_users_with_today_commits() -> list[dict]:
    """Get all users who have commits today (for daily finalization)."""
    today = date.today().isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT u.id, u.telegram_id, u.username,
                   MAX(c.score) as best_score
            FROM users u
            JOIN commits c ON u.id = c.user_id
            WHERE date(c.committed_at) = ?
            GROUP BY u.id
            """,
            (today,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


print("hello world")