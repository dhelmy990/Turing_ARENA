import asyncio
from datetime import date
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
import database as db
from config import GROUP_CHAT_ID


class AccountabilityScheduler:
    """Scheduler for daily score finalization and weekly leaderboards."""

    def __init__(self, client):
        self.client = client
        self.scheduler = AsyncIOScheduler()

    def start(self):
        """Start the scheduler with all jobs."""
        # Daily score finalization at 23:59
        self.scheduler.add_job(
            self.finalize_daily_scores,
            CronTrigger(hour=23, minute=59),
            id="daily_finalization",
            name="Finalize daily scores",
        )

        # Weekly leaderboard every Sunday at 00:05
        self.scheduler.add_job(
            self.post_weekly_leaderboard,
            CronTrigger(day_of_week="sun", hour=0, minute=5),
            id="weekly_leaderboard",
            name="Post weekly leaderboard",
        )

        self.scheduler.start()
        print("Scheduler started - daily finalization at 23:59, weekly leaderboard on Sundays")

    async def finalize_daily_scores(self):
        """Finalize scores for all users who committed today."""
        print(f"Running daily score finalization for {date.today()}")

        try:
            users_with_commits = await db.get_all_users_with_today_commits()

            for user in users_with_commits:
                best_score = user.get("best_score", 0) or 0
                await db.save_daily_score(
                    user_id=user["id"],
                    score_date=date.today(),
                    score=best_score,
                )
                print(f"  Saved score {best_score:.2f} for user {user['username']}")

            print(f"Finalized scores for {len(users_with_commits)} users")

        except Exception as e:
            print(f"Error in daily finalization: {e}")

    async def post_weekly_leaderboard(self):
        """Post the weekly leaderboard to the group chat."""
        print("Generating weekly leaderboard...")

        if not GROUP_CHAT_ID:
            print("No GROUP_CHAT_ID configured, skipping leaderboard post")
            return

        try:
            weekly_scores = await db.get_weekly_scores()

            if not weekly_scores:
                print("No scores to report")
                return

            message = "🏆 Weekly Accountability Leaderboard 🏆\n"
            message += "═" * 30 + "\n\n"

            medals = ["🥇", "🥈", "🥉"]
            for i, entry in enumerate(weekly_scores[:10]):
                medal = medals[i] if i < 3 else f"{i+1}."
                username = entry["username"] or "Unknown"
                total = entry["total_score"] or 0
                days = entry["days_active"] or 0
                avg = entry["avg_score"] or 0

                message += (
                    f"{medal} {username}\n"
                    f"   📊 Total: {total:.2f} | Days: {days}/7 | Avg: {avg:.2f}\n\n"
                )

            message += "─" * 30 + "\n"
            message += "Keep pushing! New week starts now! 💪"

            await self.client.send_message(GROUP_CHAT_ID, message)
            print("Weekly leaderboard posted successfully")

        except Exception as e:
            print(f"Error posting weekly leaderboard: {e}")

    def stop(self):
        """Stop the scheduler."""
        self.scheduler.shutdown()
