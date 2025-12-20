import database as db
from datetime import date, timedelta

async def leaderboard_msg_creator():
    weekly_scores = await db.get_weekly_scores()
    weekly_activity = await db.get_users_weekly_activity(days=7)

    if not weekly_scores:
        return "No scores recorded this week yet!"

    response = "Weekly Leaderboard\n" + "═" * 20 + "\n\n"


    # Generate date headers for calendar
    today = date.today()
    dates = [(today - timedelta(days=6 - i)) for i in range(7)]
    day_labels = " ".join([d.strftime("%a")[0] for d in dates])
    response += f"       {day_labels}\n\n"

    medals = ["🥇", "🥈", "🥉"]
    for i, entry in enumerate(weekly_scores[:10]):
        medal = medals[i] if i < 3 else f"{i+1}."
        username = entry["username"] or "Unknown"
        total = entry["total_score"] or 0
        days = entry["days_active"] or 0
        avg = entry["avg_score"] or 0
        streak = entry["current_streak"] or 0
        cumulative = entry["cumulative_avg"] or 0
        user_id = entry["id"]

        # Generate calendar for this user
        user_dates = weekly_activity.get(user_id, set())
        calendar = ""
        for d in dates:
            if d.isoformat() in user_dates:
                calendar += "✅"
            else:
                calendar += "❌"

        # Build streak display
        streak_display = f"🔥 {streak} day streak" if streak > 0 else ""

        response += f"{medal} {username}\n"
        response += f"   [{calendar}]\n"
        response += f"   Total: {total:.2f} | Days: {days} | Avg: {avg:.2f}\n"
        if cumulative > 0:
            response += f"   Moving Avg: {cumulative:.2f}"
            if streak_display:
                response += f" | {streak_display}"
            response += "\n"
        elif streak_display:
            response += f"   {streak_display}\n"
        response += "\n"

    return response