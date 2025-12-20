import asyncio
import aiosqlite
from datetime import date, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
import database as db
from config import GROUP_CHAT_ID
from helper import leaderboard_msg_creator


class AccountabilityScheduler:
    """Scheduler for daily score finalization and weekly leaderboards."""

    def __init__(self, client):
        self.client = client
        self.scheduler = AsyncIOScheduler()

    def start(self):
        """Start the scheduler with all jobs."""
        # Weekly leaderboard every day at 00:00
        self.scheduler.add_job(
            self.post_daily_leaderboard,
            CronTrigger(hour=23, minute=59),
            id="daily_leaderboard",
            name="Post daily leaderboard",
        )

        self.scheduler.add_job(
            self.limit_reset_annoucement,
            CronTrigger(hour=16, minute=0),
            id="limit_reset_announcement",
            name="Post limit reset announcement",
        )

        self.scheduler.add_job(
            self.cumulation_recalculation,
            CronTrigger(hour=23, minute=58),
            id="cumulative_recalculation",
            name="Recalculate cumulative averages",
        )

        self.scheduler.start()
        print("Scheduler started - daily finalization at 23:59, daily leaderboard at 00:00")

    async def limit_reset_annoucement(self):
        """Announce to the group chat when API limits are reset."""
        if not GROUP_CHAT_ID:
            print("No GROUP_CHAT_ID configured, skipping limit reset announcement")
            return

        try:
            message = (
                "Limits have beenreset. Go ham."
            )
            await self.client.send_message(GROUP_CHAT_ID, message)
            
        except Exception as e:
            print(f"Error posting limit reset announcement: {e}")

    async def cumulation_recalculation(self):
        """Recalculate cumulative averages for all users."""
        try:
            await db.update_cumulative_averages(update_all=True)
            print("Cumulative averages recalculated successfully")
        except Exception as e:
            print(f"Error recalculating cumulative averages: {e}")

    async def post_daily_leaderboard(self):
        """Post the weekly leaderboard to the group chat."""
        print("Generating weekly leaderboard...")

        if not GROUP_CHAT_ID:
            print("No GROUP_CHAT_ID configured, skipping leaderboard post")
            return

        try:
            message = await leaderboard_msg_creator()
            await self.client.send_message(GROUP_CHAT_ID, message)
            

        except Exception as e:
            print(f"Error posting weekly leaderboard: {e}")

    def stop(self):
        """Stop the scheduler."""
        self.scheduler.shutdown()
