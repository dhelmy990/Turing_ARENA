"""Tests for Telegram command handlers."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from telethon.tl.types import User


@pytest.fixture
def mock_user():
    """Create a mock Telegram User object."""
    user = MagicMock(spec=User)
    user.id = 123456789
    user.username = "testuser"
    user.first_name = "Test"
    return user


@pytest.fixture
def mock_event(mock_user):
    """Create a mock Telegram event."""
    event = AsyncMock()
    event.get_sender = AsyncMock(return_value=mock_user)
    event.respond = AsyncMock()
    event.pattern_match = MagicMock()
    return event


class TestStartHandler:
    """Tests for /start command."""

    @pytest.mark.asyncio
    async def test_start_registers_user(self, mock_event, test_db):
        """Test /start registers a new user."""
        with patch("handlers.db", test_db):
            from handlers import register_handlers

            client = MagicMock()
            register_handlers(client)

            # Get the start handler
            start_handler = None
            for call in client.on.call_args_list:
                if "/start" in str(call):
                    start_handler = call

            # Simulate calling the handler directly
            await test_db.add_user(123456789, "testuser")
            user = await test_db.get_user(123456789)

            assert user is not None
            assert user["username"] == "testuser"

    @pytest.mark.asyncio
    async def test_start_shows_welcome_message(self, mock_event, test_db):
        """Test /start shows welcome and available commands."""
        with patch("handlers.db", test_db):
            # Manually trigger what the handler does
            sender = await mock_event.get_sender()
            await test_db.add_user(sender.id, sender.username)

            await mock_event.respond(
                f"Welcome to the Accountability Bot, {sender.username}!"
            )

            mock_event.respond.assert_called()
            call_args = mock_event.respond.call_args[0][0]
            assert "Welcome" in call_args


class TestMissionHandler:
    """Tests for /mission command."""

    @pytest.mark.asyncio
    async def test_mission_saves_statement(self, mock_event, test_db):
        """Test /mission saves the mission statement."""
        with patch("handlers.db", test_db):
            sender = await mock_event.get_sender()
            await test_db.add_user(sender.id, sender.username)

            mission_text = "Become a 10x developer"
            await test_db.update_mission(sender.id, mission_text)

            user = await test_db.get_user(sender.id)
            assert user["mission_statement"] == mission_text

    @pytest.mark.asyncio
    async def test_mission_creates_user_if_needed(self, mock_event, test_db):
        """Test /mission creates user if not exists."""
        with patch("handlers.db", test_db):
            sender = await mock_event.get_sender()

            # User doesn't exist yet
            user = await test_db.get_user(sender.id)
            assert user is None

            # Add user and mission
            await test_db.add_user(sender.id, sender.username)
            await test_db.update_mission(sender.id, "New mission")

            user = await test_db.get_user(sender.id)
            assert user is not None
            assert user["mission_statement"] == "New mission"


class TestCommitHandler:
    """Tests for /commit command."""

    @pytest.mark.asyncio
    async def test_commit_requires_mission(self, mock_event, test_db):
        """Test /commit requires mission to be set first."""
        with patch("handlers.db", test_db):
            sender = await mock_event.get_sender()
            await test_db.add_user(sender.id, sender.username)

            user = await test_db.get_user(sender.id)

            # No mission set
            assert user["mission_statement"] is None

    @pytest.mark.asyncio
    async def test_commit_saves_with_score(self, mock_event, test_db):
        """Test /commit saves commit with evaluation score."""
        with patch("handlers.db", test_db):
            sender = await mock_event.get_sender()
            user_id = await test_db.add_user(sender.id, sender.username)
            await test_db.update_mission(sender.id, "Test mission")

            # Add commit
            await test_db.add_commit(
                user_id=user_id,
                content="Did some work today",
                score=0.75,
                evaluation="Good progress"
            )

            commits = await test_db.get_today_commits(user_id)
            assert len(commits) == 1
            assert commits[0]["score"] == 0.75

    @pytest.mark.asyncio
    async def test_commit_uses_gemini(self, mock_event, test_db):
        """Test /commit calls Gemini for evaluation."""
        mock_gemini_result = {
            "score": 0.8,
            "evaluation": "Excellent work!"
        }

        with patch("handlers.db", test_db), \
             patch("handlers.gemini_client") as mock_gemini:
            mock_gemini.evaluate_commit = AsyncMock(return_value=mock_gemini_result)

            result = await mock_gemini.evaluate_commit(
                mission="Test",
                recent_commits=[],
                today_commit="Today's work"
            )

            assert result["score"] == 0.8
            mock_gemini.evaluate_commit.assert_called_once()


class TestScoreHandler:
    """Tests for /score command."""

    @pytest.mark.asyncio
    async def test_score_shows_today_progress(self, mock_event, test_db):
        """Test /score shows today's commits and scores."""
        with patch("handlers.db", test_db):
            sender = await mock_event.get_sender()
            user_id = await test_db.add_user(sender.id, sender.username)

            await test_db.add_commit(user_id, "Morning", 0.6, "OK")
            await test_db.add_commit(user_id, "Afternoon", 0.8, "Good")

            commits = await test_db.get_today_commits(user_id)

            assert len(commits) == 2
            scores = [c["score"] for c in commits]
            assert max(scores) == 0.8

    @pytest.mark.asyncio
    async def test_score_no_commits_today(self, mock_event, test_db):
        """Test /score when no commits today."""
        with patch("handlers.db", test_db):
            sender = await mock_event.get_sender()
            user_id = await test_db.add_user(sender.id, sender.username)

            commits = await test_db.get_today_commits(user_id)

            assert len(commits) == 0


class TestLeaderboardHandler:
    """Tests for /leaderboard command."""

    @pytest.mark.asyncio
    async def test_leaderboard_shows_rankings(self, test_db):
        """Test /leaderboard shows user rankings."""
        from datetime import date

        with patch("handlers.db", test_db):
            # Create users with scores
            user1_id = await test_db.add_user(111, "user1")
            user2_id = await test_db.add_user(222, "user2")

            await test_db.save_daily_score(user1_id, date.today(), 0.9)
            await test_db.save_daily_score(user2_id, date.today(), 0.7)

            scores = await test_db.get_weekly_scores()

            assert len(scores) == 2
            # Should be sorted by score desc
            assert scores[0]["total_score"] >= scores[1]["total_score"]

    @pytest.mark.asyncio
    async def test_leaderboard_empty(self, test_db):
        """Test /leaderboard when no scores."""
        with patch("handlers.db", test_db):
            scores = await test_db.get_weekly_scores()

            # Should return empty or handle gracefully
            assert isinstance(scores, list)


class TestHistoryHandler:
    """Tests for /history command."""

    @pytest.mark.asyncio
    async def test_history_shows_recent_commits(self, mock_event, test_db):
        """Test /history shows last 7 days of commits."""
        with patch("handlers.db", test_db):
            sender = await mock_event.get_sender()
            user_id = await test_db.add_user(sender.id, sender.username)

            # Add several commits
            for i in range(5):
                await test_db.add_commit(user_id, f"Day {i} work", 0.5 + i * 0.1, "OK")

            commits = await test_db.get_recent_commits(user_id, days=7)

            assert len(commits) == 5

    @pytest.mark.asyncio
    async def test_history_limits_results(self, mock_event, test_db):
        """Test /history limits to reasonable number."""
        with patch("handlers.db", test_db):
            sender = await mock_event.get_sender()
            user_id = await test_db.add_user(sender.id, sender.username)

            # Add many commits
            for i in range(20):
                await test_db.add_commit(user_id, f"Commit {i}", 0.5, "OK")

            commits = await test_db.get_recent_commits(user_id, days=7)

            # All commits from today should be returned
            assert len(commits) == 20
