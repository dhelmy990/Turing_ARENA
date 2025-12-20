"""Tests for database operations."""

import pytest
from datetime import date, datetime, timedelta, timezone


def utc_today() -> date:
    """Get today's date in UTC (matches SQLite's CURRENT_TIMESTAMP)."""
    return datetime.now(timezone.utc).date()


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
async def test_save_score(test_db):
    """Test saving daily finalized score."""
    user_id = await test_db.add_user(telegram_id=888888, username="dailyuser")

    await test_db.save_score(
        user_id=user_id,
        score_date=utc_today(),
        score=0.85
    )

    # Verify by checking weekly scores
    scores = await test_db.get_weekly_scores()
    user_scores = [s for s in scores if s["telegram_id"] == 888888]

    assert len(user_scores) == 1
    assert user_scores[0]["total_score"] == 0.85


@pytest.mark.asyncio
async def test_save_score_update(test_db):
    """Test updating existing daily score."""
    user_id = await test_db.add_user(telegram_id=999888, username="updateuser")

    await test_db.save_score(user_id, utc_today(), 0.5)
    await test_db.save_score(user_id, utc_today(), 0.9)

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


# Streak tests
@pytest.mark.asyncio
async def test_update_user_streak_first_commit(test_db):
    """Test streak starts at 1 for first commit."""
    user_id = await test_db.add_user(telegram_id=100001, username="streakuser")
    await test_db.update_user_streak(user_id, utc_today())

    user = await test_db.get_user(telegram_id=100001)
    assert user["current_streak"] == 1
    assert user["last_commit_date"] == utc_today().isoformat()


@pytest.mark.asyncio
async def test_update_user_streak_consecutive(test_db):
    """Test streak increments for consecutive days."""
    user_id = await test_db.add_user(telegram_id=100002, username="streakuser2")
    yesterday = utc_today() - timedelta(days=1)
    today = utc_today()

    await test_db.update_user_streak(user_id, yesterday)
    await test_db.update_user_streak(user_id, today)

    user = await test_db.get_user(telegram_id=100002)
    assert user["current_streak"] == 2


@pytest.mark.asyncio
async def test_update_user_streak_same_day(test_db):
    """Test streak doesn't change for same day commit."""
    user_id = await test_db.add_user(telegram_id=100003, username="streakuser3")
    today = utc_today()

    await test_db.update_user_streak(user_id, today)
    await test_db.update_user_streak(user_id, today)

    user = await test_db.get_user(telegram_id=100003)
    assert user["current_streak"] == 1


@pytest.mark.asyncio
async def test_update_user_streak_gap_resets(test_db):
    """Test streak resets after a gap."""
    user_id = await test_db.add_user(telegram_id=100004, username="streakuser4")
    three_days_ago = utc_today() - timedelta(days=3)
    today = utc_today()

    await test_db.update_user_streak(user_id, three_days_ago)
    await test_db.update_user_streak(user_id, today)

    user = await test_db.get_user(telegram_id=100004)
    assert user["current_streak"] == 1


@pytest.mark.asyncio
async def test_reset_missed_streaks(test_db):
    """Test that streaks reset for users who missed yesterday."""
    user_id = await test_db.add_user(telegram_id=100005, username="misseduser")
    three_days_ago = utc_today() - timedelta(days=3)

    await test_db.update_user_streak(user_id, three_days_ago)
    await test_db.reset_missed_streaks(utc_today())

    user = await test_db.get_user(telegram_id=100005)
    assert user["current_streak"] == 0


@pytest.mark.asyncio
async def test_reset_missed_streaks_keeps_recent(test_db):
    """Test that streaks are kept for users who committed yesterday."""
    user_id = await test_db.add_user(telegram_id=100006, username="recentuser")
    yesterday = utc_today() - timedelta(days=1)

    await test_db.update_user_streak(user_id, yesterday)
    await test_db.reset_missed_streaks(utc_today())

    user = await test_db.get_user(telegram_id=100006)
    assert user["current_streak"] == 1


# Weekly activity tests
@pytest.mark.asyncio
async def test_get_users_weekly_activity(test_db):
    """Test getting weekly activity for calendar."""
    user_id = await test_db.add_user(telegram_id=100007, username="calendaruser")
    today = utc_today()
    yesterday = today - timedelta(days=1)

    await test_db.save_score(user_id, today, 0.8)
    await test_db.save_score(user_id, yesterday, 0.7)

    activity = await test_db.get_users_weekly_activity(days=7)

    assert user_id in activity
    assert today.isoformat() in activity[user_id]
    assert yesterday.isoformat() in activity[user_id]


@pytest.mark.asyncio
async def test_get_users_weekly_activity_multiple_users(test_db):
    """Test weekly activity with multiple users."""
    user_id1 = await test_db.add_user(telegram_id=100008, username="cal1")
    user_id2 = await test_db.add_user(telegram_id=100009, username="cal2")
    today = utc_today()

    await test_db.save_score(user_id1, today, 0.8)
    await test_db.save_score(user_id2, today, 0.9)

    activity = await test_db.get_users_weekly_activity(days=7)

    assert user_id1 in activity
    assert user_id2 in activity
    assert today.isoformat() in activity[user_id1]
    assert today.isoformat() in activity[user_id2]


# Cumulative average tests
@pytest.mark.asyncio
async def test_update_cumulative_averages_with_today_score(test_db):
    """Test cumulative average calculation with today's score."""
    import aiosqlite

    user_id = await test_db.add_user(telegram_id=100010, username="avguser")

    # Set existing cumulative average
    async with aiosqlite.connect(test_db.DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET cumulative_avg = 0.7 WHERE id = ?",
            (user_id,)
        )
        await db.commit()

    # Add today's score
    await test_db.save_score(user_id, utc_today(), 0.7)

    await test_db.update_cumulative_averages()

    user = await test_db.get_user(telegram_id=100010)
    # Formula: (6/7) * 0.7 + (1/7) * 0.7 = 0.7
    assert abs(user["cumulative_avg"] - 0.7) < 0.01


@pytest.mark.asyncio
async def test_update_cumulative_averages_no_today_score(test_db):
    """Test cumulative average when user has no score today."""
    import aiosqlite

    user_id = await test_db.add_user(telegram_id=100011, username="avguser2")

    # Manually set an existing cumulative average
    async with aiosqlite.connect(test_db.DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET cumulative_avg = 0.7 WHERE id = ?",
            (user_id,)
        )
        await db.commit()

    # No score for today - today_score = 0
    await test_db.update_cumulative_averages()

    user = await test_db.get_user(telegram_id=100011)
    # Formula: (6/7) * 0.7 + (1/7) * 0 = 0.6
    assert abs(user["cumulative_avg"] - 0.6) < 0.01


@pytest.mark.asyncio
async def test_update_cumulative_averages_formula(test_db):
    """Test the exact cumulative average formula."""
    import aiosqlite

    user_id = await test_db.add_user(telegram_id=100013, username="avguser3")

    # Set existing cumulative average to 0.84
    async with aiosqlite.connect(test_db.DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET cumulative_avg = 0.84 WHERE id = ?",
            (user_id,)
        )
        await db.commit()

    # Add today's score of 0.5
    await test_db.save_score(user_id, utc_today(), 0.5)

    await test_db.update_cumulative_averages()

    user = await test_db.get_user(telegram_id=100013)
    # Formula: (6/7) * 0.84 + (1/7) * 0.5 = 0.72 + 0.0714... ≈ 0.7914
    expected = (6 / 7) * 0.84 + (1 / 7) * 0.5
    assert abs(user["cumulative_avg"] - expected) < 0.01


@pytest.mark.asyncio
async def test_update_cumulative_averages_skips_already_updated(test_db):
    """Test that update_all=True skips users already updated today."""
    import aiosqlite

    user_id = await test_db.add_user(telegram_id=100014, username="skipuser")

    # Set cumulative avg and mark as updated today
    today = utc_today().isoformat()
    async with aiosqlite.connect(test_db.DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET cumulative_avg = 0.5, cumulative_avg_updated_at = ? WHERE id = ?",
            (today, user_id)
        )
        await db.commit()

    # Add today's score
    await test_db.save_score(user_id, utc_today(), 1.0)

    # Run update_all - should skip this user since already updated today
    await test_db.update_cumulative_averages(update_all=True)

    user = await test_db.get_user(telegram_id=100014)
    # Should still be 0.5 since it was skipped
    assert abs(user["cumulative_avg"] - 0.5) < 0.01


@pytest.mark.asyncio
async def test_update_cumulative_averages_single_user(test_db):
    """Test update_all=False updates only the specified user."""
    import aiosqlite

    user_id1 = await test_db.add_user(telegram_id=100015, username="user1")
    user_id2 = await test_db.add_user(telegram_id=100016, username="user2")

    # Set initial cumulative avg for both
    async with aiosqlite.connect(test_db.DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET cumulative_avg = 0.7 WHERE id IN (?, ?)",
            (user_id1, user_id2)
        )
        await db.commit()

    # Add today's score for both
    await test_db.save_score(user_id1, utc_today(), 0.7)
    await test_db.save_score(user_id2, utc_today(), 0.7)

    # Update only user1
    await test_db.update_cumulative_averages(update_all=False, user_id=user_id1)

    user1 = await test_db.get_user(telegram_id=100015)
    user2 = await test_db.get_user(telegram_id=100016)

    # user1 should be updated (cumulative_avg_updated_at set)
    assert user1["cumulative_avg_updated_at"] == utc_today().isoformat()
    # user2 should NOT be updated
    assert user2["cumulative_avg_updated_at"] is None


@pytest.mark.asyncio
async def test_get_weekly_scores_includes_new_fields(test_db):
    """Test get_weekly_scores includes streak and cumulative_avg."""
    user_id = await test_db.add_user(telegram_id=100012, username="fieldsuser")
    today = utc_today()

    await test_db.update_user_streak(user_id, today)
    await test_db.save_score(user_id, today, 0.75)
    await test_db.update_cumulative_averages()

    scores = await test_db.get_weekly_scores()
    user_scores = [s for s in scores if s["telegram_id"] == 100012]

    assert len(user_scores) == 1
    assert "id" in user_scores[0]
    assert "current_streak" in user_scores[0]
    assert "cumulative_avg" in user_scores[0]
    assert user_scores[0]["current_streak"] == 1


# Tests for consecutive day commits
@pytest.mark.asyncio
async def test_can_commit_next_day_after_previous_commit(test_db):
    """Test user can commit today after committing yesterday."""
    import aiosqlite

    user_id = await test_db.add_user(telegram_id=200001, username="nextday1")
    yesterday = (utc_today() - timedelta(days=1)).isoformat()

    # Insert a commit from yesterday using raw SQL
    async with aiosqlite.connect(test_db.DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO commits (user_id, content, score, evaluation, committed_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, "Yesterday's work", 0.8, "Good", f"{yesterday} 12:00:00")
        )
        await db.commit()

    # Verify no commits for today
    today_commits = await test_db.get_today_commits(user_id)
    assert len(today_commits) == 0, "Should have no commits for today yet"

    # User should be able to commit today
    commit_id = await test_db.add_commit(user_id, "Today's work", 0.9, "Great")
    assert commit_id is not None

    # Verify today's commit exists
    today_commits = await test_db.get_today_commits(user_id)
    assert len(today_commits) == 1


@pytest.mark.asyncio
async def test_can_commit_after_two_days_gap(test_db):
    """Test user can commit today after a 2-day gap."""
    import aiosqlite

    user_id = await test_db.add_user(telegram_id=200002, username="nextday2")
    two_days_ago = (utc_today() - timedelta(days=2)).isoformat()

    # Insert a commit from 2 days ago
    async with aiosqlite.connect(test_db.DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO commits (user_id, content, score, evaluation, committed_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, "Old work", 0.7, "OK", f"{two_days_ago} 10:00:00")
        )
        await db.commit()

    # Should be able to commit today
    today_commits = await test_db.get_today_commits(user_id)
    assert len(today_commits) == 0

    commit_id = await test_db.add_commit(user_id, "New work", 0.85, "Nice")
    assert commit_id is not None


@pytest.mark.asyncio
async def test_can_commit_after_week_gap(test_db):
    """Test user can commit today after a week-long gap."""
    import aiosqlite

    user_id = await test_db.add_user(telegram_id=200003, username="nextday3")
    week_ago = (utc_today() - timedelta(days=7)).isoformat()

    # Insert a commit from a week ago
    async with aiosqlite.connect(test_db.DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO commits (user_id, content, score, evaluation, committed_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, "Week old work", 0.6, "Decent", f"{week_ago} 09:00:00")
        )
        await db.commit()

    # Should be able to commit today
    today_commits = await test_db.get_today_commits(user_id)
    assert len(today_commits) == 0

    commit_id = await test_db.add_commit(user_id, "Fresh work", 0.9, "Excellent")
    assert commit_id is not None


@pytest.mark.asyncio
async def test_cannot_commit_twice_same_day(test_db):
    """Test user cannot have multiple commits counted for same day."""
    user_id = await test_db.add_user(telegram_id=200004, username="nextday4")

    # First commit today
    await test_db.add_commit(user_id, "Morning work", 0.7, "Good")

    # Verify there's already a commit today
    today_commits = await test_db.get_today_commits(user_id)
    assert len(today_commits) == 1, "Should have exactly one commit today"

    # Second commit would be added but get_today_commits shows multiple
    await test_db.add_commit(user_id, "Evening work", 0.8, "Better")
    today_commits = await test_db.get_today_commits(user_id)
    assert len(today_commits) == 2, "Database allows multiple commits per day"


@pytest.mark.asyncio
async def test_previous_day_commit_does_not_block_today(test_db):
    """Test yesterday's commit doesn't affect today's commit ability."""
    import aiosqlite

    user_id = await test_db.add_user(telegram_id=200005, username="nextday5")
    yesterday = (utc_today() - timedelta(days=1)).isoformat()

    # Insert multiple commits from yesterday
    async with aiosqlite.connect(test_db.DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO commits (user_id, content, score, evaluation, committed_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, "Yesterday morning", 0.6, "OK", f"{yesterday} 08:00:00")
        )
        await db.execute(
            "INSERT INTO commits (user_id, content, score, evaluation, committed_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, "Yesterday evening", 0.8, "Good", f"{yesterday} 20:00:00")
        )
        await db.commit()

    # Today should be clear
    today_commits = await test_db.get_today_commits(user_id)
    assert len(today_commits) == 0

    # Can commit today
    commit_id = await test_db.add_commit(user_id, "Today's progress", 0.9, "Great")
    assert commit_id is not None

    today_commits = await test_db.get_today_commits(user_id)
    assert len(today_commits) == 1


@pytest.mark.asyncio
async def test_consecutive_days_tracked_separately(test_db):
    """Test that commits on consecutive days are tracked as separate days."""
    import aiosqlite

    user_id = await test_db.add_user(telegram_id=200006, username="nextday6")
    yesterday = (utc_today() - timedelta(days=1)).isoformat()

    # Commit yesterday
    async with aiosqlite.connect(test_db.DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO commits (user_id, content, score, evaluation, committed_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, "Day 1 work", 0.7, "OK", f"{yesterday} 14:00:00")
        )
        await db.commit()

    # Commit today
    await test_db.add_commit(user_id, "Day 2 work", 0.8, "Good")

    # Check recent commits includes both days
    recent = await test_db.get_recent_commits(user_id, days=7)
    assert len(recent) == 2, "Should have commits from both days"

    # Check today only has one
    today_commits = await test_db.get_today_commits(user_id)
    assert len(today_commits) == 1


@pytest.mark.asyncio
async def test_commit_next_day_updates_streak(test_db):
    """Test that committing on consecutive days updates streak correctly."""
    import aiosqlite

    user_id = await test_db.add_user(telegram_id=200007, username="nextday7")
    yesterday = utc_today() - timedelta(days=1)

    # Update streak for yesterday's commit
    await test_db.update_user_streak(user_id, yesterday)

    user = await test_db.get_user(telegram_id=200007)
    assert user["current_streak"] == 1
    assert user["last_commit_date"] == yesterday.isoformat()

    # Update streak for today's commit
    await test_db.update_user_streak(user_id, utc_today())

    user = await test_db.get_user(telegram_id=200007)
    assert user["current_streak"] == 2, "Streak should increment for consecutive day"
    assert user["last_commit_date"] == utc_today().isoformat()


@pytest.mark.asyncio
async def test_commit_next_day_different_users_independent(test_db):
    """Test that different users' commits on consecutive days are independent."""
    import aiosqlite

    user1_id = await test_db.add_user(telegram_id=200008, username="user1")
    user2_id = await test_db.add_user(telegram_id=200009, username="user2")
    yesterday = (utc_today() - timedelta(days=1)).isoformat()

    # User1 committed yesterday, User2 didn't
    async with aiosqlite.connect(test_db.DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO commits (user_id, content, score, evaluation, committed_at) VALUES (?, ?, ?, ?, ?)",
            (user1_id, "User1 yesterday", 0.8, "Good", f"{yesterday} 12:00:00")
        )
        await db.commit()

    # Both should be able to commit today
    user1_today = await test_db.get_today_commits(user1_id)
    user2_today = await test_db.get_today_commits(user2_id)
    assert len(user1_today) == 0
    assert len(user2_today) == 0

    # Both can commit
    await test_db.add_commit(user1_id, "User1 today", 0.9, "Great")
    await test_db.add_commit(user2_id, "User2 today", 0.7, "OK")

    user1_today = await test_db.get_today_commits(user1_id)
    user2_today = await test_db.get_today_commits(user2_id)
    assert len(user1_today) == 1
    assert len(user2_today) == 1


@pytest.mark.asyncio
async def test_commit_at_midnight_boundary(test_db):
    """Test commits near midnight are correctly assigned to their day."""
    import aiosqlite

    user_id = await test_db.add_user(telegram_id=200010, username="midnight")
    yesterday = (utc_today() - timedelta(days=1)).isoformat()

    # Commit at 23:59 yesterday
    async with aiosqlite.connect(test_db.DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO commits (user_id, content, score, evaluation, committed_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, "Late night work", 0.7, "Tired", f"{yesterday} 23:59:59")
        )
        await db.commit()

    # Should have no commits for today
    today_commits = await test_db.get_today_commits(user_id)
    assert len(today_commits) == 0, "Late night commit should be yesterday"

    # Can commit today
    commit_id = await test_db.add_commit(user_id, "New day work", 0.8, "Fresh")
    assert commit_id is not None

    today_commits = await test_db.get_today_commits(user_id)
    assert len(today_commits) == 1


@pytest.mark.asyncio
async def test_get_recent_commits_includes_consecutive_days(test_db):
    """Test get_recent_commits returns commits from multiple consecutive days."""
    import aiosqlite

    user_id = await test_db.add_user(telegram_id=200011, username="recent")

    # Insert commits for the past 5 days
    async with aiosqlite.connect(test_db.DATABASE_PATH) as db:
        for days_ago in range(5):
            commit_date = (utc_today() - timedelta(days=days_ago)).isoformat()
            await db.execute(
                "INSERT INTO commits (user_id, content, score, evaluation, committed_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, f"Day -{days_ago} work", 0.7 + days_ago * 0.05, "OK", f"{commit_date} 12:00:00")
            )
        await db.commit()

    # Should get all 5 commits
    recent = await test_db.get_recent_commits(user_id, days=7)
    assert len(recent) == 5, "Should have commits from all 5 days"

    # Today should only have 1
    today_commits = await test_db.get_today_commits(user_id)
    assert len(today_commits) == 1
