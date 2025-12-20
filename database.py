import aiosqlite
from datetime import datetime, date, timedelta, timezone
from typing import Optional
from config import DATABASE_PATH


def utc_today() -> date:
    """Get today's date in UTC (matches SQLite's CURRENT_TIMESTAMP)."""
    return datetime.now(timezone.utc).date()

#if the cumulative_avg is set to 0.0 then will that affect moving average

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    telegram_id INTEGER UNIQUE NOT NULL,
    username TEXT,
    mission_statement TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    current_streak INTEGER DEFAULT 0,
    last_commit_date DATE,
    cumulative_avg REAL DEFAULT 0.0,
    cumulative_avg_updated_at DATE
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

        # Migration: Add new columns to existing databases
        migrations = [
            "ALTER TABLE users ADD COLUMN cumulative_avg_updated_at DATE",
        ]
        for migration in migrations:
            try:
                await db.execute(migration)
            except aiosqlite.OperationalError:
                pass  # Column already exists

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
    since = (utc_today() - timedelta(days=days)).isoformat()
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
    today = utc_today().isoformat()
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


# Score operations
async def save_score(user_id: int, score_date: date, score: float):
    """Save or update daily finalized score."""
    #DIEGO: If a one already exist for the day, then aiosqlite.IntegrityError is thrown

    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            """
            INSERT INTO daily_scores (user_id, date, final_score)
            VALUES (?, ?, ?)
            """,
            (user_id, score_date.isoformat(), score, score),
        )
        await db.commit()


async def get_weekly_scores() -> list[dict]:
    """Get aggregated scores for all users over the past week."""
    week_ago = (utc_today() - timedelta(days=7)).isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT u.id, u.telegram_id, u.username,
                   u.current_streak, u.cumulative_avg,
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

# Streak operations
async def update_cumulative_averages(update_all: bool = True, user_id: Optional[int] = None):
    """Update cumulative moving average based on today's score.

    Formula: new_avg = (6/7) * previous_cumulative_avg + (1/7) * today_score
    If no score for today, today_score = 0

    Args:
        update_all: If True, update all users who haven't been updated today.
                   If False, only update the specified user_id.
        user_id: Required when update_all=False. The user to update.
    """
    assert (update_all or user_id is not None), "user_id must be provided if update_all is False"

    today = utc_today().isoformat()

    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row

        if update_all:
            # Get all users who haven't been updated today
            cursor = await db.execute(
                """SELECT u.id, u.cumulative_avg, u.cumulative_avg_updated_at,
                          ds.final_score as today_score
                   FROM users u
                   LEFT JOIN daily_scores ds ON u.id = ds.user_id AND ds.date = ?
                   WHERE u.cumulative_avg_updated_at IS NULL
                      OR u.cumulative_avg_updated_at < ?""",
                (today, today),
            )
        else:
            if user_id is None:
                return
            # Get only the specified user
            cursor = await db.execute(
                """SELECT u.id, u.cumulative_avg, u.cumulative_avg_updated_at,
                          ds.final_score as today_score
                   FROM users u
                   LEFT JOIN daily_scores ds ON u.id = ds.user_id AND ds.date = ?
                   WHERE u.id = ?""",
                (today, user_id),
            )

        rows = await cursor.fetchall()

        for row in rows:
            uid = row["id"]
            old_cumulative = row["cumulative_avg"] or 0.0
            today_score = row["today_score"] if row["today_score"] is not None else 0.0

            # Formula: new_avg = (6/7) * previous_cumulative_avg + (1/7) * today_score
            new_cumulative = (6 / 7) * old_cumulative + (1 / 7) * today_score

            await db.execute(
                "UPDATE users SET cumulative_avg = ?, cumulative_avg_updated_at = ? WHERE id = ?",
                (new_cumulative, today, uid),
            )

        await db.commit()


#DEFUNCT FUNCTIONS. DON'T USE.
async def get_all_users_with_today_commits() -> list[dict]:
    """Get all users who have commits today (for daily finalization)."""
    today = utc_today().isoformat()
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
    


async def update_user_streak(user_id: int, commit_date: date):
    """Update user's streak based on commit date."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT current_streak, last_commit_date FROM users WHERE id = ?",
            (user_id,),
        )
        row = await cursor.fetchone()

        if not row:
            return

        current_streak = row["current_streak"] or 0
        last_date_str = row["last_commit_date"]

        if last_date_str:
            last_date = date.fromisoformat(last_date_str)
            days_diff = (commit_date - last_date).days

            if days_diff == 1:
                # Consecutive day - increment streak
                new_streak = current_streak + 1
            elif days_diff == 0:
                # Same day - no change
                new_streak = current_streak
            else:
                # Gap in commits - reset streak
                new_streak = 1
        else:
            # First commit ever
            new_streak = 1

        await db.execute(
            """UPDATE users
               SET current_streak = ?, last_commit_date = ?
               WHERE id = ?""",
            (new_streak, commit_date.isoformat(), user_id),
        )
        await db.commit()


async def reset_missed_streaks(today: date):
    """Reset streaks for users who didn't commit yesterday."""
    yesterday = (today - timedelta(days=1)).isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        # Reset streak to 0 for users whose last_commit_date is before yesterday
        await db.execute(
            """UPDATE users
               SET current_streak = 0
               WHERE last_commit_date IS NOT NULL
               AND last_commit_date < ?""",
            (yesterday,),
        )
        await db.commit()


async def get_users_weekly_activity(days: int = 7) -> dict[int, set[str]]:
    """Get set of active dates for each user in the past N days.

    Returns: Dict mapping user_id to set of ISO date strings.
    """
    start_date = (utc_today() - timedelta(days=days - 1)).isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            """SELECT user_id, date FROM daily_scores
               WHERE date >= ?""",
            (start_date,),
        )
        rows = await cursor.fetchall()

        activity = {}
        for user_id, date_str in rows:
            if user_id not in activity:
                activity[user_id] = set()
            activity[user_id].add(date_str)

        return activity