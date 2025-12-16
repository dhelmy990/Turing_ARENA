"""Pytest configuration and shared fixtures."""

import os
import sys
import pytest
import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Set test environment variables before importing config
os.environ["TELEGRAM_API_ID"] = "12345"
os.environ["TELEGRAM_API_HASH"] = "test_hash"
os.environ["TELEGRAM_BOT_TOKEN"] = "test_token"
os.environ["GEMINI_API_KEY"] = "test_gemini_key"


@pytest.fixture(scope="session")
def event_loop():
    """Create an event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def temp_db_path(tmp_path):
    """Provide a temporary database path."""
    return tmp_path / "test_accountability.db"


@pytest.fixture
async def test_db(temp_db_path, monkeypatch):
    """Initialize a test database."""
    import database as db

    # Patch the database path
    monkeypatch.setattr(db, "DATABASE_PATH", temp_db_path)

    # Initialize the database
    await db.init_db()

    yield db

    # Cleanup
    if temp_db_path.exists():
        temp_db_path.unlink()


@pytest.fixture
def mock_telegram_user():
    """Create a mock Telegram user."""
    user = MagicMock()
    user.id = 123456789
    user.username = "testuser"
    user.first_name = "Test"
    return user


@pytest.fixture
def mock_telegram_event(mock_telegram_user):
    """Create a mock Telegram event."""
    event = AsyncMock()
    event.get_sender = AsyncMock(return_value=mock_telegram_user)
    event.respond = AsyncMock()
    event.pattern_match = MagicMock()
    return event


@pytest.fixture
def mock_gemini_response():
    """Create a mock Gemini response."""
    return {
        "score": 0.75,
        "evaluation": "Good progress on your goals today."
    }
