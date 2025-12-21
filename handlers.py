from datetime import date, timedelta
from telethon import events
from telethon.tl.types import User
import database as db
import gemini_client
import langchain_agents as agents
import aiosqlite
from config import GROUP_CHAT_ID
from helper import leaderboard_msg_creator

def register_handlers(client):
    """Register all command handlers with the Telethon client."""

    @client.on(events.NewMessage(pattern=r'^/start$', chats = GROUP_CHAT_ID))
    async def start_handler(event):
        """Handle /start command - register user."""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        username = sender.username or sender.first_name or "Unknown"
        user_id = await db.add_user(sender.id, username)

        await event.respond(
            f"Welcome to the Accountability Bot, {username}!\n\n"
            f"**Core Commands:**\n"
            f"  /mission <text> - Set your mission statement\n"
            f"  /commit <text> - Submit your daily progress\n"
            f"  /score - View your current score\n"
            f"  /leaderboard - View weekly rankings\n"
            f"  /history - View your recent commits\n\n"
            f"**Project Tracking:**\n"
            f"  /project - View project commands\n"
            f"  /project add <name> - Add a new project\n"
            f"  /project list - View your projects\n"
            f"  /project analyze - Get AI time allocation analysis\n\n"
            f"Start by setting your mission with /mission"
        )

    @client.on(events.NewMessage(pattern=r'^/mission\s+(.+)$', chats=GROUP_CHAT_ID))
    async def mission_handler(event):
        """Handle /mission command - set mission statement."""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        mission_text = event.pattern_match.group(1).strip()

        # Ensure user exists
        user = await db.get_user(sender.id)
        if not user:
            await db.add_user(sender.id, sender.username)
            user = await db.get_user(sender.id)

        await db.update_mission(sender.id, mission_text)

        # Store mission in vector database for context
        agents.store_mission_in_vector_db(user["id"], mission_text)

        await event.respond(
            f"Mission statement updated!\n\n"
            f"Your mission:\n\"{mission_text}\"\n\n"
            f"Now use /commit to report your daily progress."
        )

    @client.on(events.NewMessage(pattern=r'^/commit\s+(.+)$', chats=GROUP_CHAT_ID))
    async def commit_handler(event):
        """Handle /commit command - submit daily progress with multi-prompt evaluation."""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        commit_text = event.pattern_match.group(1).strip()

        # Get user
        user = await db.get_user(sender.id)
        if not user:
            await db.add_user(sender.id, sender.username)
            user = await db.get_user(sender.id)

        # Check for mission statement
        if not user.get("mission_statement"):
            await event.respond(
                "Please set your mission statement first with /mission <text>"
            )
            return

        # Check if user already committed today
        today_commits = await db.get_today_commits(user["id"])
        if today_commits:
            await event.respond(
                "You've already submitted a commit today.\n"
                "Come back tomorrow to submit your next progress update!"
            )
            return

        # Send "thinking" message
        thinking_msg = await event.respond("Evaluating your commit with multi-prompt analysis...")

        # Get recent commits for context
        recent_commits = await db.get_recent_commits(user["id"], days=7)

        # Evaluate with LangChain multi-prompt agent
        try:
            result = await agents.evaluate_commit_multi_prompt(
                mission=user["mission_statement"],
                commit_content=commit_text,
                recent_commits=recent_commits,
                user_id=user["id"],
            )
        except Exception as e:
            # Log the actual error for debugging
            print(f"LangChain agent error: {type(e).__name__}: {e}")
            # Fallback to simple Gemini evaluation
            try:
                result = await gemini_client.evaluate_commit(
                    mission=user["mission_statement"],
                    recent_commits=recent_commits,
                    today_commit=commit_text,
                )
                # Add placeholder values for detailed scores
                result["heart_score"] = result["score"]
                result["heart_evaluation"] = ""
                result["understanding_score"] = result["score"]
                result["understanding_evaluation"] = ""
                result["progress_score"] = result["score"]
                result["progress_evaluation"] = ""
                result["final_score"] = result["score"]
                result["final_evaluation"] = result["evaluation"]
            except Exception:
                await thinking_msg.delete()
                await event.respond(
                    "Evaluation failed. Please try again later."
                )
                return

        # Suggest project association
        project_id = None
        try:
            user_projects = await db.get_user_projects(user["id"], status="active")
            if user_projects:
                suggestion = await agents.suggest_project_for_commit(
                    commit_content=commit_text,
                    existing_projects=user_projects,
                    mission=user["mission_statement"]
                )
                if suggestion.get("action") == "match" and suggestion.get("confidence", 0) > 0.7:
                    project = await db.get_project_by_name(user["id"], suggestion["project_name"])
                    if project:
                        project_id = project["id"]
        except Exception:
            pass  # Project suggestion is optional

        # Save commit with detailed scores
        try:
            today = date.today()
            await db.save_score(
                user_id=user["id"],
                score_date=today,
                score=result['final_score'],
            )

            await db.add_commit_with_detailed_scores(
                user_id=user["id"],
                content=commit_text,
                score=result["final_score"],
                evaluation=result["final_evaluation"],
                heart_score=result["heart_score"],
                understanding_score=result["understanding_score"],
                progress_score=result["progress_score"],
                heart_evaluation=result["heart_evaluation"],
                understanding_evaluation=result["understanding_evaluation"],
                progress_evaluation=result["progress_evaluation"],
                project_id=project_id,
            )

            await db.update_cumulative_averages(user_id=user["id"])

            # Store in vector DB for future context
            project_name = None
            if project_id:
                project = await db.get_project(project_id)
                project_name = project["name"] if project else None

            agents.store_commit_in_vector_db(
                user_id=user["id"],
                content=commit_text,
                evaluation=result["final_evaluation"],
                score=result["final_score"],
                project_name=project_name,
            )

        except aiosqlite.IntegrityError:
            await event.respond("You've already committed your work for today!")
            await thinking_msg.delete()
            return

        except Exception as e:
            print(f"Error in daily finalization: {e}")

        # Format detailed score display
        final_score = result["final_score"]
        score_pct = int(final_score * 100)
        score_bar = "█" * (score_pct // 10) + "░" * (10 - score_pct // 10)

        heart_pct = int(result["heart_score"] * 100)
        understanding_pct = int(result["understanding_score"] * 100)
        progress_pct = int(result["progress_score"] * 100)

        # Delete thinking message and send result
        await thinking_msg.delete()

        response = (
            f"Commit recorded!\n\n"
            f"**Final Score: {final_score:.2f} ({score_pct}%)**\n"
            f"[{score_bar}]\n\n"
            f"**Breakdown:**\n"
            f"❤️ Heart: {result['heart_score']:.2f} ({heart_pct}%)\n"
            f"🧠 Understanding: {result['understanding_score']:.2f} ({understanding_pct}%)\n"
            f"📈 Progress: {result['progress_score']:.2f} ({progress_pct}%)\n\n"
            f"**Evaluation:**\n{result['final_evaluation']}"
        )

        if project_id:
            project = await db.get_project(project_id)
            if project:
                response += f"\n\n📁 Linked to project: {project['name']}"

        await event.respond(response)

        

    @client.on(events.NewMessage(pattern=r'^/score$', chats=GROUP_CHAT_ID))
    async def score_handler(event):
        """Handle /score command - view current day's score."""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        user = await db.get_user(sender.id)
        if not user:
            await event.respond("Please /start first to register.")
            return

        today_commits = await db.get_today_commits(user["id"])

        if not today_commits:
            await event.respond(
                "No commits today yet!\n"
                "Use /commit <text> to submit your progress."
            )
            return

        commit = today_commits[0]
        score = commit["score"] or 0
        score_pct = int(score * 100)
        score_bar = "█" * (score_pct // 10) + "░" * (10 - score_pct // 10)

        content_preview = commit["content"][:50]
        if len(commit["content"]) > 50:
            content_preview += "..."

        await event.respond(
            f"Today's Progress\n"
            f"{'─' * 20}\n"
            f"Score: {score:.2f} ({score_pct}%)\n"
            f"[{score_bar}]\n\n"
            f"Commit: \"{content_preview}\""
        )

    @client.on(events.NewMessage(pattern=r'^/leaderboard$', chats=GROUP_CHAT_ID))
    async def leaderboard_handler(event):
        """Handle /leaderboard command - view weekly rankings."""
        message = await leaderboard_msg_creator()
        await event.respond(message)

    @client.on(events.NewMessage(pattern=r'^/history$', chats=GROUP_CHAT_ID))
    async def history_handler(event):
        """Handle /history command - view recent commits."""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        user = await db.get_user(sender.id)
        if not user:
            await event.respond("Please /start first to register.")
            return

        recent = await db.get_recent_commits(user["id"], days=7)

        if not recent:
            await event.respond(
                "No commits in the last 7 days.\n"
                "Use /commit <text> to submit your progress."
            )
            return

        response = "Your Recent Commits (7 days)\n" + "─" * 25 + "\n\n"

        for commit in recent[:10]:
            date_str = commit["committed_at"][:10] if commit["committed_at"] else "N/A"
            score = commit["score"] or 0
            content = commit["content"]

            response += f"[{date_str}] {score:.2f}\n  \"{content}\"\n\n"

        await event.respond(response)

    @client.on(events.NewMessage(pattern=r'^/mission$', chats=GROUP_CHAT_ID))
    async def mission_view_handler(event):
        """Handle /mission without text - view current mission."""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        user = await db.get_user(sender.id)
        if not user:
            await event.respond("Please /start first to register.")
            return

        mission = user.get("mission_statement")
        if mission:
            await event.respond(
                f"Your current mission:\n\n\"{mission}\"\n\n"
                f"To update, use /mission <new mission text>"
            )
        else:
            await event.respond(
                "You haven't set a mission statement yet.\n"
                "Use /mission <text> to set one."
            )
