import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Base directory
BASE_DIR = Path(__file__).parent

# Telegram configuration
TELEGRAM_API_ID = int(os.getenv("TELEGRAM_API_ID", 0))
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

# Gemini configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# HuggingFace configuration (for embeddings)
HUGGINGFACE_API_KEY = os.getenv("HUGGINGFACE_API_KEY", "")

# Group chat ID (optional - bot works in any chat if not set)
GROUP_CHAT_ID = os.getenv("GROUP_CHAT_ID")
if GROUP_CHAT_ID:
    GROUP_CHAT_ID = int(GROUP_CHAT_ID)

# Data directory (can be overridden for Railway volume mount)
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data")))

# Database configuration
DATABASE_PATH = DATA_DIR / "accountability.db"

# Vector store path (for HuggingFace embeddings)
VECTOR_STORE_PATH = DATA_DIR / "vector_store"

# Telethon session path (stored in data dir for persistence)
SESSION_PATH = str(DATA_DIR / "accountability_bot")

# Scoring rubric (hardcoded for toy version)
SCORING_RUBRIC = """
- 0.0-0.2: No meaningful progress, off-track, or counterproductive activities
- 0.2-0.4: Minimal effort, some awareness of goals but little action
- 0.4-0.6: Average day, some progress toward goals
- 0.6-0.8: Good progress, activities aligned with mission
- 0.8-1.0: Exceptional day, fully aligned with mission and highly productive
"""

def validate_config():
    """Validate that all required configuration is present."""
    errors = []

    if not TELEGRAM_API_ID:
        errors.append("TELEGRAM_API_ID is not set")
    if not TELEGRAM_API_HASH:
        errors.append("TELEGRAM_API_HASH is not set")
    if not TELEGRAM_BOT_TOKEN:
        errors.append("TELEGRAM_BOT_TOKEN is not set")
    if not GEMINI_API_KEY:
        errors.append("GEMINI_API_KEY is not set")

    if errors:
        raise ValueError("Configuration errors:\n" + "\n".join(f"  - {e}" for e in errors))
