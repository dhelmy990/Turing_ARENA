"""Tests for database operations."""

import pytest
from datetime import date, datetime, timedelta


@pytest.mark.asyncio
async def test_init_db(test_db):
    """Test database initialization creates tables."""
    import aiosqlite

    async with aiosqlite.connect(test_db.DATABASE_PATH) as conn:
        cursor = await conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
        tables = await cursor.fetchall()
        table_names = [t[0] for t in tables]

    assert "users" in table_names
    assert "commits" in table_names
    assert "daily_scores" in table_names


@pytest.mark.asyncio
async def test_add_user_new(test_db):
    """Test adding a new user."""
    user_id = await test_db.add_user(telegram_id=111111, username="newuser")

    assert user_id is not None
    assert user_id > 0


@pytest.mark.asyncio
async def test_add_user_existing(test_db):
    """Test adding an existing user returns same ID."""
    user_id1 = await test_db.add_user(telegram_id=222222, username="existinguser")
    user_id2 = await test_db.add_user(telegram_id=222222, username="existinguser")

    assert user_id1 == user_id2


@pytest.mark.asyncio
async def test_get_user(test_db):
    """Test retrieving a user."""
    await test_db.add_user(telegram_id=333333, username="getuser")
    user = await test_db.get_user(telegram_id=333333)

    assert user is not None
    assert user["telegram_id"] == 333333
    assert user["username"] == "getuser"


@pytest.mark.asyncio
async def test_get_user_not_found(test_db):
    """Test retrieving non-existent user returns None."""
    user = await test_db.get_user(telegram_id=999999)

    assert user is None


@pytest.mark.asyncio
async def test_update_mission(test_db):
    """Test updating mission statement."""
    await test_db.add_user(telegram_id=444444, username="missionuser")
    result = await test_db.update_mission(
        telegram_id=444444,
        mission="Become a better developer"
    )

    assert result is True

    user = await test_db.get_user(telegram_id=444444)
    assert user["mission_statement"] == "Become a better developer"


@pytest.mark.asyncio
async def test_add_commit(test_db):
    """Test adding a commit."""
    user_id = await test_db.add_user(telegram_id=555555, username="commituser")
    commit_id = await test_db.add_commit(
        user_id=user_id,
        content="Worked on project X today",
        score=0.8,
        evaluation="Great progress!"
    )

    assert commit_id is not None
    assert commit_id > 0


@pytest.mark.asyncio
async def test_get_recent_commits(test_db):
    """Test retrieving recent commits."""
    user_id = await test_db.add_user(telegram_id=666666, username="recentuser")

    # Add multiple commits
    await test_db.add_commit(user_id, "Day 1 work", 0.6, "Good")
    await test_db.add_commit(user_id, "Day 2 work", 0.7, "Better")
    await test_db.add_commit(user_id, "Day 3 work", 0.8, "Best")

    commits = await test_db.get_recent_commits(user_id, days=7)

    assert len(commits) == 3
    # Should be ordered by most recent first
    assert commits[0]["content"] == "Day 3 work"


@pytest.mark.asyncio
async def test_get_today_commits(test_db):
    """Test retrieving today's commits."""
    user_id = await test_db.add_user(telegram_id=777777, username="todayuser")

    await test_db.add_commit(user_id, "Morning work", 0.5, "OK")
    await test_db.add_commit(user_id, "Afternoon work", 0.7, "Good")

    commits = await test_db.get_today_commits(user_id)

    assert len(commits) == 2


@pytest.mark.asyncio
async def test_save_daily_score(test_db):
    """Test saving daily finalized score."""
    user_id = await test_db.add_user(telegram_id=888888, username="dailyuser")

    await test_db.save_daily_score(
        user_id=user_id,
        score_date=date.today(),
        score=0.85
    )

    # Verify by checking weekly scores
    scores = await test_db.get_weekly_scores()
    user_scores = [s for s in scores if s["telegram_id"] == 888888]

    assert len(user_scores) == 1
    assert user_scores[0]["total_score"] == 0.85


@pytest.mark.asyncio
async def test_save_daily_score_update(test_db):
    """Test updating existing daily score."""
    user_id = await test_db.add_user(telegram_id=999888, username="updateuser")

    await test_db.save_daily_score(user_id, date.today(), 0.5)
    await test_db.save_daily_score(user_id, date.today(), 0.9)

    scores = await test_db.get_weekly_scores()
    user_scores = [s for s in scores if s["telegram_id"] == 999888]

    # Should have updated to 0.9, not added
    assert len(user_scores) == 1
    assert user_scores[0]["total_score"] == 0.9


@pytest.mark.asyncio
async def test_get_weekly_scores_empty(test_db):
    """Test weekly scores when no data."""
    # Fresh database with no daily scores
    scores = await test_db.get_weekly_scores()

    # Should return empty list or only users with scores
    assert isinstance(scores, list)


@pytest.mark.asyncio
async def test_get_all_users_with_today_commits(test_db):
    """Test getting users who committed today."""
    user_id1 = await test_db.add_user(telegram_id=111222, username="user1")
    user_id2 = await test_db.add_user(telegram_id=111333, username="user2")

    await test_db.add_commit(user_id1, "User 1 work", 0.7, "Good")
    await test_db.add_commit(user_id2, "User 2 work", 0.8, "Great")

    users = await test_db.get_all_users_with_today_commits()

    assert len(users) >= 2
    telegram_ids = [u["telegram_id"] for u in users]
    assert 111222 in telegram_ids
    assert 111333 in telegram_ids
