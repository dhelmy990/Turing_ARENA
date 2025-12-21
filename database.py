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
    -- Multi-prompt evaluation scores (3 criteria)
    heart_score REAL,           -- Was the user's heart in their actions?
    understanding_score REAL,   -- How thorough was their understanding?
    progress_score REAL,        -- Was this real progress with tangible outcomes?
    heart_evaluation TEXT,
    understanding_evaluation TEXT,
    progress_evaluation TEXT,
    project_id INTEGER,         -- Optional link to project
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS daily_scores (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    date DATE NOT NULL,
    final_score REAL NOT NULL,
    UNIQUE(user_id, date),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    status TEXT DEFAULT 'active',  -- active, paused, completed, abandoned
    time_invested_minutes INTEGER DEFAULT 0,
    last_activity TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    progress_percentage REAL DEFAULT 0.0,
    priority INTEGER DEFAULT 5,  -- 1-10 priority scale
    estimated_completion_hours REAL,
    FOREIGN KEY (user_id) REFERENCES users(id),
    UNIQUE(user_id, name)
);

CREATE TABLE IF NOT EXISTS project_sessions (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    duration_minutes INTEGER NOT NULL,
    notes TEXT,
    session_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id),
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
            # Multi-prompt evaluation columns
            "ALTER TABLE commits ADD COLUMN heart_score REAL",
            "ALTER TABLE commits ADD COLUMN understanding_score REAL",
            "ALTER TABLE commits ADD COLUMN progress_score REAL",
            "ALTER TABLE commits ADD COLUMN heart_evaluation TEXT",
            "ALTER TABLE commits ADD COLUMN understanding_evaluation TEXT",
            "ALTER TABLE commits ADD COLUMN progress_evaluation TEXT",
            "ALTER TABLE commits ADD COLUMN project_id INTEGER",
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
            (user_id, score_date.isoformat(), score),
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


# ============================================
# Project Operations
# ============================================

async def add_project(
    user_id: int,
    name: str,
    description: Optional[str] = None,
    priority: int = 5,
    estimated_hours: Optional[float] = None
) -> int:
    """Add a new project for a user."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            """INSERT INTO projects
               (user_id, name, description, priority, estimated_completion_hours)
               VALUES (?, ?, ?, ?, ?)""",
            (user_id, name, description, priority, estimated_hours),
        )
        await db.commit()
        return cursor.lastrowid


async def get_project(project_id: int) -> Optional[dict]:
    """Get project by ID."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM projects WHERE id = ?", (project_id,)
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def get_project_by_name(user_id: int, name: str) -> Optional[dict]:
    """Get project by user ID and name."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM projects WHERE user_id = ? AND name = ?",
            (user_id, name),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def get_user_projects(user_id: int, status: Optional[str] = None) -> list[dict]:
    """Get all projects for a user, optionally filtered by status."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        if status:
            cursor = await db.execute(
                """SELECT * FROM projects
                   WHERE user_id = ? AND status = ?
                   ORDER BY priority DESC, last_activity DESC""",
                (user_id, status),
            )
        else:
            cursor = await db.execute(
                """SELECT * FROM projects
                   WHERE user_id = ?
                   ORDER BY priority DESC, last_activity DESC""",
                (user_id,),
            )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def update_project(
    project_id: int,
    name: Optional[str] = None,
    description: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[int] = None,
    progress_percentage: Optional[float] = None,
    estimated_hours: Optional[float] = None
) -> bool:
    """Update project fields."""
    updates = []
    values = []

    if name is not None:
        updates.append("name = ?")
        values.append(name)
    if description is not None:
        updates.append("description = ?")
        values.append(description)
    if status is not None:
        updates.append("status = ?")
        values.append(status)
    if priority is not None:
        updates.append("priority = ?")
        values.append(priority)
    if progress_percentage is not None:
        updates.append("progress_percentage = ?")
        values.append(progress_percentage)
    if estimated_hours is not None:
        updates.append("estimated_completion_hours = ?")
        values.append(estimated_hours)

    if not updates:
        return False

    values.append(project_id)

    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            f"UPDATE projects SET {', '.join(updates)} WHERE id = ?",
            values,
        )
        await db.commit()
        return cursor.rowcount > 0


async def delete_project(project_id: int) -> bool:
    """Delete a project."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            "DELETE FROM projects WHERE id = ?", (project_id,)
        )
        await db.commit()
        return cursor.rowcount > 0


async def log_project_session(
    project_id: int,
    user_id: int,
    duration_minutes: int,
    notes: Optional[str] = None
) -> int:
    """Log a work session on a project."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        # Insert session record
        cursor = await db.execute(
            """INSERT INTO project_sessions
               (project_id, user_id, duration_minutes, notes)
               VALUES (?, ?, ?, ?)""",
            (project_id, user_id, duration_minutes, notes),
        )
        session_id = cursor.lastrowid

        # Update project time invested and last activity
        await db.execute(
            """UPDATE projects
               SET time_invested_minutes = time_invested_minutes + ?,
                   last_activity = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (duration_minutes, project_id),
        )
        await db.commit()
        return session_id


async def get_project_sessions(project_id: int, limit: int = 10) -> list[dict]:
    """Get recent sessions for a project."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """SELECT * FROM project_sessions
               WHERE project_id = ?
               ORDER BY session_date DESC
               LIMIT ?""",
            (project_id, limit),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def get_user_project_stats(user_id: int) -> dict:
    """Get aggregated project statistics for a user."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row

        # Get project counts by status
        cursor = await db.execute(
            """SELECT status, COUNT(*) as count
               FROM projects WHERE user_id = ?
               GROUP BY status""",
            (user_id,),
        )
        status_counts = {row["status"]: row["count"] for row in await cursor.fetchall()}

        # Get total time invested
        cursor = await db.execute(
            """SELECT SUM(time_invested_minutes) as total_minutes
               FROM projects WHERE user_id = ?""",
            (user_id,),
        )
        row = await cursor.fetchone()
        total_minutes = row["total_minutes"] or 0

        # Get time invested per project (for opportunity cost analysis)
        cursor = await db.execute(
            """SELECT name, time_invested_minutes, status, priority
               FROM projects WHERE user_id = ? AND time_invested_minutes > 0
               ORDER BY time_invested_minutes DESC""",
            (user_id,),
        )
        time_by_project = [dict(row) for row in await cursor.fetchall()]

        return {
            "status_counts": status_counts,
            "total_minutes": total_minutes,
            "total_hours": round(total_minutes / 60, 1),
            "time_by_project": time_by_project,
        }


# ============================================
# Enhanced Commit Operations (Multi-prompt evaluation)
# ============================================

async def add_commit_with_detailed_scores(
    user_id: int,
    content: str,
    score: float,
    evaluation: str,
    heart_score: float,
    understanding_score: float,
    progress_score: float,
    heart_evaluation: str,
    understanding_evaluation: str,
    progress_evaluation: str,
    project_id: Optional[int] = None
) -> int:
    """Add a new commit with detailed multi-prompt evaluation scores."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            """INSERT INTO commits
               (user_id, content, score, evaluation,
                heart_score, understanding_score, progress_score,
                heart_evaluation, understanding_evaluation, progress_evaluation,
                project_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, content, score, evaluation,
             heart_score, understanding_score, progress_score,
             heart_evaluation, understanding_evaluation, progress_evaluation,
             project_id),
        )
        await db.commit()
        return cursor.lastrowid


async def get_detailed_commit_history(user_id: int, days: int = 7) -> list[dict]:
    """Get commits with detailed scores for the last N days."""
    since = (utc_today() - timedelta(days=days)).isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """SELECT c.*, p.name as project_name
               FROM commits c
               LEFT JOIN projects p ON c.project_id = p.id
               WHERE c.user_id = ? AND date(c.committed_at) >= ?
               ORDER BY c.id DESC""",
            (user_id, since),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]