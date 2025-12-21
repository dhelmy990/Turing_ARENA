#!/usr/bin/env python3
"""
Accountability Bot - A Telegram bot for tracking daily progress and accountability.

Usage:
    1. Copy .env.example to .env and fill in your credentials
    2. pip install -r requirements.txt
    3. python bot.py
"""

import asyncio
from telethon import TelegramClient

from config import (
    TELEGRAM_API_ID,
    TELEGRAM_API_HASH,
    TELEGRAM_BOT_TOKEN,
    SESSION_PATH,
    DATA_DIR,
    VECTOR_STORE_PATH,
    validate_config,
)
import database as db
from handlers import register_handlers
from project_handlers import register_project_handlers
from scheduler import AccountabilityScheduler
import datetime
from datetime import date, timedelta


async def main():
    """Main entry point for the bot."""
    print("Starting Accountability Bot...")

    # Validate configuration
    try:
        validate_config()
    except ValueError as e:
        print(f"Configuration error:\n{e}")
        print("\nPlease copy .env.example to .env and fill in your credentials.")
        return

    # Ensure data directory exists
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    VECTOR_STORE_PATH.mkdir(parents=True, exist_ok=True)

    # Initialize database
    print("Initializing database...")
    await db.init_db()

    # Create Telethon client (use SESSION_PATH for Railway persistence)
    client = TelegramClient(
        SESSION_PATH,
        TELEGRAM_API_ID,
        TELEGRAM_API_HASH,
    )

    # Start client with bot token
    print("Connecting to Telegram...")
    await client.start(bot_token=TELEGRAM_BOT_TOKEN)

    # Register command handlers
    print("Registering handlers...")
    register_handlers(client)
    register_project_handlers(client)

    # Initialize and start scheduler
    print("Starting scheduler...")
    scheduler = AccountabilityScheduler(client)
    scheduler.start()

    # Get bot info
    me = await client.get_me()
    print(f"\nBot started successfully!")
    print(f"Bot username: @{me.username}")
    print(f"Bot ID: {me.id}")
    print("\nAvailable commands:")
    print("  Core:")
    print("    /start - Register and see help")
    print("    /mission <text> - Set mission statement")
    print("    /commit <text> - Submit daily progress (multi-prompt evaluation)")
    print("    /score - View today's score")
    print("    /leaderboard - View weekly rankings")
    print("    /history - View recent commits")
    print("  Projects:")
    print("    /project - View project commands")
    print("    /project add <name> - Add a new project")
    print("    /project list - View your projects")
    print("    /project log <name> <minutes> - Log time")
    print("    /project analyze - AI time allocation analysis")
    print("\nPress Ctrl+C to stop the bot.")

    # Run until disconnected
    try:
        await client.run_until_disconnected()
    finally:
        scheduler.stop()
        print("\nBot stopped.")





if __name__ == "__main__":
    asyncio.run(main())
