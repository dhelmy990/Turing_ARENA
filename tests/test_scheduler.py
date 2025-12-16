"""Tests for scheduler functionality."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import date


class TestAccountabilityScheduler:
    """Tests for the AccountabilityScheduler class."""

    def test_scheduler_initialization(self):
        """Test scheduler initializes correctly."""
        from scheduler import AccountabilityScheduler

        mock_client = MagicMock()
        scheduler = AccountabilityScheduler(mock_client)

        assert scheduler.client == mock_client
        assert scheduler.scheduler is not None

    def test_scheduler_start_adds_jobs(self):
        """Test scheduler adds daily and weekly jobs."""
        from scheduler import AccountabilityScheduler

        mock_client = MagicMock()
        scheduler = AccountabilityScheduler(mock_client)

        with patch.object(scheduler.scheduler, "add_job") as mock_add_job, \
             patch.object(scheduler.scheduler, "start"):
            scheduler.start()

            # Should add 2 jobs: daily and weekly
            assert mock_add_job.call_count == 2

            job_ids = [call.kwargs["id"] for call in mock_add_job.call_args_list]
            assert "daily_finalization" in job_ids
            assert "weekly_leaderboard" in job_ids


class TestFinalizeDailyScores:
    """Tests for daily score finalization."""

    @pytest.mark.asyncio
    async def test_finalize_saves_best_scores(self, test_db):
        """Test daily finalization saves best score for each user."""
        from scheduler import AccountabilityScheduler

        with patch("scheduler.db", test_db):
            # Create user with multiple commits
            user_id = await test_db.add_user(111, "testuser")
            await test_db.add_commit(user_id, "Morning", 0.6, "OK")
            await test_db.add_commit(user_id, "Afternoon", 0.9, "Great")
            await test_db.add_commit(user_id, "Evening", 0.7, "Good")

            mock_client = MagicMock()
            scheduler = AccountabilityScheduler(mock_client)

            await scheduler.finalize_daily_scores()

            # Check daily score was saved
            scores = await test_db.get_weekly_scores()
            user_score = next((s for s in scores if s["telegram_id"] == 111), None)

            assert user_score is not None
            assert user_score["total_score"] == 0.9  # Best score

    @pytest.mark.asyncio
    async def test_finalize_handles_no_commits(self, test_db):
        """Test daily finalization handles users with no commits."""
        from scheduler import AccountabilityScheduler

        with patch("scheduler.db", test_db):
            # Create user without commits
            await test_db.add_user(222, "nocommituser")

            mock_client = MagicMock()
            scheduler = AccountabilityScheduler(mock_client)

            # Should not raise error
            await scheduler.finalize_daily_scores()

    @pytest.mark.asyncio
    async def test_finalize_multiple_users(self, test_db):
        """Test daily finalization works for multiple users."""
        from scheduler import AccountabilityScheduler

        with patch("scheduler.db", test_db):
            user1_id = await test_db.add_user(333, "user1")
            user2_id = await test_db.add_user(444, "user2")

            await test_db.add_commit(user1_id, "User1 work", 0.8, "Good")
            await test_db.add_commit(user2_id, "User2 work", 0.6, "OK")

            mock_client = MagicMock()
            scheduler = AccountabilityScheduler(mock_client)

            await scheduler.finalize_daily_scores()

            scores = await test_db.get_weekly_scores()
            assert len(scores) >= 2


class TestWeeklyLeaderboard:
    """Tests for weekly leaderboard posting."""

    @pytest.mark.asyncio
    async def test_leaderboard_posts_to_group(self, test_db):
        """Test weekly leaderboard posts to configured group."""
        from scheduler import AccountabilityScheduler

        with patch("scheduler.db", test_db), \
             patch("scheduler.GROUP_CHAT_ID", 12345):

            user_id = await test_db.add_user(555, "leaderuser")
            await test_db.save_daily_score(user_id, date.today(), 0.85)

            mock_client = AsyncMock()
            scheduler = AccountabilityScheduler(mock_client)

            await scheduler.post_weekly_leaderboard()

            mock_client.send_message.assert_called_once()
            call_args = mock_client.send_message.call_args

            assert call_args[0][0] == 12345  # GROUP_CHAT_ID
            assert "Leaderboard" in call_args[0][1]

    @pytest.mark.asyncio
    async def test_leaderboard_skips_without_group_id(self, test_db):
        """Test leaderboard skips posting if no group ID configured."""
        from scheduler import AccountabilityScheduler

        with patch("scheduler.db", test_db), \
             patch("scheduler.GROUP_CHAT_ID", None):

            mock_client = AsyncMock()
            scheduler = AccountabilityScheduler(mock_client)

            await scheduler.post_weekly_leaderboard()

            mock_client.send_message.assert_not_called()

    @pytest.mark.asyncio
    async def test_leaderboard_handles_no_scores(self, test_db):
        """Test leaderboard handles empty scores gracefully."""
        from scheduler import AccountabilityScheduler

        with patch("scheduler.db", test_db), \
             patch("scheduler.GROUP_CHAT_ID", 12345):

            mock_client = AsyncMock()
            scheduler = AccountabilityScheduler(mock_client)

            # Should not raise error with empty scores
            await scheduler.post_weekly_leaderboard()

    @pytest.mark.asyncio
    async def test_leaderboard_shows_top_10(self, test_db):
        """Test leaderboard limits to top 10 users."""
        from scheduler import AccountabilityScheduler

        with patch("scheduler.db", test_db), \
             patch("scheduler.GROUP_CHAT_ID", 12345):

            # Create 15 users with scores
            for i in range(15):
                user_id = await test_db.add_user(1000 + i, f"user{i}")
                await test_db.save_daily_score(user_id, date.today(), 0.5 + i * 0.03)

            mock_client = AsyncMock()
            scheduler = AccountabilityScheduler(mock_client)

            await scheduler.post_weekly_leaderboard()

            mock_client.send_message.assert_called_once()
            message = mock_client.send_message.call_args[0][1]

            # Count users mentioned (should be max 10)
            user_mentions = message.count("user")
            assert user_mentions <= 10


class TestSchedulerStop:
    """Tests for scheduler shutdown."""

    def test_scheduler_stop(self):
        """Test scheduler stops cleanly."""
        from scheduler import AccountabilityScheduler

        mock_client = MagicMock()
        scheduler = AccountabilityScheduler(mock_client)

        with patch.object(scheduler.scheduler, "shutdown") as mock_shutdown:
            scheduler.stop()
            mock_shutdown.assert_called_once()
