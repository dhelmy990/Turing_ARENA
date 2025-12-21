"""
Project management Telegram handlers.

Commands:
- /project add <name> - Add a new project
- /project list - List all projects
- /project update <name> <field> <value> - Update a project
- /project delete <name> - Delete a project
- /project log <name> <minutes> [notes] - Log time on a project
- /project stats - View project statistics and opportunity cost
- /project analyze - Get AI analysis of time allocation
"""

from telethon import events
from telethon.tl.types import User
import database as db
from config import GROUP_CHAT_ID
import langchain_agents as agents


def register_project_handlers(client):
    """Register all project-related command handlers."""

    @client.on(events.NewMessage(pattern=r'^/project\s+add\s+(.+)$', chats=GROUP_CHAT_ID))
    async def project_add_handler(event):
        """Handle /project add <name> [--desc description] [--priority N] [--hours N]"""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        # Get user
        user = await db.get_user(sender.id)
        if not user:
            await event.respond("Please /start first to register.")
            return

        args = event.pattern_match.group(1).strip()

        # Parse arguments
        parts = args.split("--")
        name = parts[0].strip()
        description = None
        priority = 5
        estimated_hours = None

        for part in parts[1:]:
            part = part.strip()
            if part.startswith("desc "):
                description = part[5:].strip()
            elif part.startswith("priority "):
                try:
                    priority = int(part[9:].strip())
                    priority = max(1, min(10, priority))
                except ValueError:
                    pass
            elif part.startswith("hours "):
                try:
                    estimated_hours = float(part[6:].strip())
                except ValueError:
                    pass

        if not name:
            await event.respond(
                "Usage: /project add <name> [--desc description] "
                "[--priority 1-10] [--hours estimated]"
            )
            return

        # Check if project already exists
        existing = await db.get_project_by_name(user["id"], name)
        if existing:
            await event.respond(f"Project '{name}' already exists.")
            return

        try:
            project_id = await db.add_project(
                user_id=user["id"],
                name=name,
                description=description,
                priority=priority,
                estimated_hours=estimated_hours
            )

            # Store in vector DB for context
            agents.store_project_in_vector_db(
                user_id=user["id"],
                project_name=name,
                description=description or "",
                status="active"
            )

            response = f"Project '{name}' created!\n\n"
            response += f"Priority: {priority}/10\n"
            if description:
                response += f"Description: {description}\n"
            if estimated_hours:
                response += f"Estimated: {estimated_hours}h\n"
            response += f"\nUse /project log {name} <minutes> to track time."

            await event.respond(response)

        except Exception as e:
            await event.respond(f"Error creating project: {str(e)}")

    @client.on(events.NewMessage(pattern=r'^/project\s+list$', chats=GROUP_CHAT_ID))
    async def project_list_handler(event):
        """Handle /project list - show all projects."""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        user = await db.get_user(sender.id)
        if not user:
            await event.respond("Please /start first to register.")
            return

        projects = await db.get_user_projects(user["id"])

        if not projects:
            await event.respond(
                "No projects yet!\n"
                "Use /project add <name> to create one."
            )
            return

        response = "Your Projects\n" + "─" * 25 + "\n\n"

        status_emoji = {
            "active": "🟢",
            "paused": "⏸️",
            "completed": "✅",
            "abandoned": "❌"
        }

        for p in projects:
            emoji = status_emoji.get(p["status"], "⚪")
            hours = p["time_invested_minutes"] / 60
            progress = p.get("progress_percentage", 0)

            response += f"{emoji} **{p['name']}**\n"
            response += f"   Priority: {p.get('priority', 5)}/10 | "
            response += f"Time: {hours:.1f}h | "
            response += f"Progress: {progress:.0f}%\n"

            if p.get("description"):
                desc = p["description"][:50]
                if len(p["description"]) > 50:
                    desc += "..."
                response += f"   {desc}\n"
            response += "\n"

        await event.respond(response)

    @client.on(events.NewMessage(pattern=r'^/project\s+update\s+(\S+)\s+(\S+)\s+(.+)$', chats=GROUP_CHAT_ID))
    async def project_update_handler(event):
        """Handle /project update <name> <field> <value>"""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        user = await db.get_user(sender.id)
        if not user:
            await event.respond("Please /start first to register.")
            return

        name = event.pattern_match.group(1).strip()
        field = event.pattern_match.group(2).strip().lower()
        value = event.pattern_match.group(3).strip()

        project = await db.get_project_by_name(user["id"], name)
        if not project:
            await event.respond(f"Project '{name}' not found.")
            return

        valid_fields = ["status", "priority", "progress", "description", "hours"]
        if field not in valid_fields:
            await event.respond(
                f"Invalid field. Valid fields: {', '.join(valid_fields)}"
            )
            return

        try:
            if field == "status":
                valid_statuses = ["active", "paused", "completed", "abandoned"]
                if value not in valid_statuses:
                    await event.respond(
                        f"Invalid status. Valid: {', '.join(valid_statuses)}"
                    )
                    return
                await db.update_project(project["id"], status=value)
            elif field == "priority":
                priority = max(1, min(10, int(value)))
                await db.update_project(project["id"], priority=priority)
            elif field == "progress":
                progress = max(0, min(100, float(value)))
                await db.update_project(project["id"], progress_percentage=progress)
            elif field == "description":
                await db.update_project(project["id"], description=value)
            elif field == "hours":
                await db.update_project(project["id"], estimated_hours=float(value))

            await event.respond(f"Updated {field} for '{name}'.")

        except ValueError:
            await event.respond(f"Invalid value for {field}.")
        except Exception as e:
            await event.respond(f"Error updating project: {str(e)}")

    @client.on(events.NewMessage(pattern=r'^/project\s+delete\s+(.+)$', chats=GROUP_CHAT_ID))
    async def project_delete_handler(event):
        """Handle /project delete <name>"""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        user = await db.get_user(sender.id)
        if not user:
            await event.respond("Please /start first to register.")
            return

        name = event.pattern_match.group(1).strip()

        project = await db.get_project_by_name(user["id"], name)
        if not project:
            await event.respond(f"Project '{name}' not found.")
            return

        await db.delete_project(project["id"])
        await event.respond(f"Project '{name}' deleted.")

    @client.on(events.NewMessage(pattern=r'^/project\s+log\s+(\S+)\s+(\d+)(.*)$', chats=GROUP_CHAT_ID))
    async def project_log_handler(event):
        """Handle /project log <name> <minutes> [notes]"""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        user = await db.get_user(sender.id)
        if not user:
            await event.respond("Please /start first to register.")
            return

        name = event.pattern_match.group(1).strip()
        minutes = int(event.pattern_match.group(2).strip())
        notes = event.pattern_match.group(3).strip() if event.pattern_match.group(3) else None

        project = await db.get_project_by_name(user["id"], name)
        if not project:
            await event.respond(f"Project '{name}' not found.")
            return

        await db.log_project_session(
            project_id=project["id"],
            user_id=user["id"],
            duration_minutes=minutes,
            notes=notes
        )

        total_hours = (project["time_invested_minutes"] + minutes) / 60

        await event.respond(
            f"Logged {minutes} minutes on '{name}'.\n"
            f"Total time invested: {total_hours:.1f}h"
        )

    @client.on(events.NewMessage(pattern=r'^/project\s+stats$', chats=GROUP_CHAT_ID))
    async def project_stats_handler(event):
        """Handle /project stats - view aggregated statistics."""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        user = await db.get_user(sender.id)
        if not user:
            await event.respond("Please /start first to register.")
            return

        stats = await db.get_user_project_stats(user["id"])

        if not stats["time_by_project"]:
            await event.respond(
                "No project activity yet.\n"
                "Use /project log <name> <minutes> to track time."
            )
            return

        response = "Project Statistics\n" + "─" * 25 + "\n\n"

        # Status counts
        status_counts = stats["status_counts"]
        if status_counts:
            response += "By Status:\n"
            for status, count in status_counts.items():
                response += f"  {status}: {count}\n"
            response += "\n"

        # Total time
        response += f"Total Time Invested: {stats['total_hours']}h\n\n"

        # Time breakdown
        response += "Time by Project:\n"
        for p in stats["time_by_project"][:10]:
            hours = p["time_invested_minutes"] / 60
            pct = (p["time_invested_minutes"] / stats["total_minutes"] * 100) if stats["total_minutes"] > 0 else 0
            bar_len = int(pct / 10)
            bar = "█" * bar_len + "░" * (10 - bar_len)
            response += f"  {p['name']}: {hours:.1f}h ({pct:.0f}%)\n"
            response += f"  [{bar}]\n"

        await event.respond(response)

    @client.on(events.NewMessage(pattern=r'^/project\s+analyze$', chats=GROUP_CHAT_ID))
    async def project_analyze_handler(event):
        """Handle /project analyze - AI analysis of time allocation."""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        user = await db.get_user(sender.id)
        if not user:
            await event.respond("Please /start first to register.")
            return

        if not user.get("mission_statement"):
            await event.respond(
                "Please set your mission first with /mission <text>\n"
                "This helps analyze how projects align with your goals."
            )
            return

        projects = await db.get_user_projects(user["id"])

        if not projects:
            await event.respond(
                "No projects to analyze.\n"
                "Use /project add <name> to create some."
            )
            return

        thinking_msg = await event.respond("Analyzing your projects...")

        try:
            analysis = await agents.analyze_project_opportunity_cost(
                projects=projects,
                mission=user["mission_statement"],
                total_hours=40.0
            )

            response = "Project Analysis\n" + "─" * 25 + "\n\n"
            response += f"**Analysis:**\n{analysis['analysis']}\n\n"

            if analysis.get("recommendations"):
                response += "**Recommendations:**\n"
                for i, rec in enumerate(analysis["recommendations"], 1):
                    response += f"{i}. {rec}\n"
                response += "\n"

            if analysis.get("time_allocation"):
                response += "**Suggested Time Rebalancing:**\n"
                for name, alloc in analysis["time_allocation"].items():
                    current = alloc.get("current_pct", 0)
                    recommended = alloc.get("recommended_pct", 0)
                    diff = recommended - current
                    arrow = "↑" if diff > 0 else "↓" if diff < 0 else "→"
                    response += f"  {name}: {current:.0f}% {arrow} {recommended:.0f}%\n"

            response += f"\nTotal invested: {analysis.get('total_invested_hours', 0):.1f}h"

            await thinking_msg.delete()
            await event.respond(response)

        except Exception as e:
            await thinking_msg.delete()
            await event.respond(f"Error analyzing projects: {str(e)}")

    @client.on(events.NewMessage(pattern=r'^/project$', chats=GROUP_CHAT_ID))
    async def project_help_handler(event):
        """Handle /project - show help."""
        sender = await event.get_sender()
        if not isinstance(sender, User):
            return

        await event.respond(
            "Project Commands\n" + "─" * 25 + "\n\n"
            "/project add <name> [--desc text] [--priority 1-10] [--hours N]\n"
            "  Create a new project\n\n"
            "/project list\n"
            "  List all your projects\n\n"
            "/project update <name> <field> <value>\n"
            "  Update project (fields: status, priority, progress, description, hours)\n\n"
            "/project delete <name>\n"
            "  Delete a project\n\n"
            "/project log <name> <minutes> [notes]\n"
            "  Log time spent on a project\n\n"
            "/project stats\n"
            "  View aggregated statistics\n\n"
            "/project analyze\n"
            "  Get AI analysis of time allocation and opportunity cost"
        )
