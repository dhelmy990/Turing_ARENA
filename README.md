# Accountability Bot

A Telegram bot for tracking daily progress among friends. Players submit daily "commits" describing their progress, which are evaluated by Gemini AI against their personal mission statement.

## Features

- `/start` - Register and see available commands
- `/mission <text>` - Set your personal mission statement
- `/commit <text>` - Submit daily progress (scored 0-1 by Gemini)
- `/score` - View today's score
- `/leaderboard` - Weekly rankings
- `/history` - Past 7 days of commits

## Quick Start (Local)

```bash
# 1. Clone and enter directory
cd /home/dhelmy990/Turing_ARENA

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or: venv\Scripts\activate  # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env with your credentials (see below)

# 5. Run the bot
python bot.py

# 6. Run tests (optional)
pytest
```

---

## Environment Variables

### Where to Set Them

| Environment | Location |
|-------------|----------|
| **Local Development** | `.env` file in project root |
| **Railway** | Dashboard → Project → Variables tab |
| **Docker** | `-e` flags or `docker-compose.yml` |

### Required Variables

| Variable | Description | How to Get |
|----------|-------------|------------|
| `TELEGRAM_API_ID` | Telegram API ID (integer) | [my.telegram.org/apps](https://my.telegram.org/apps) |
| `TELEGRAM_API_HASH` | Telegram API hash (string) | [my.telegram.org/apps](https://my.telegram.org/apps) |
| `TELEGRAM_BOT_TOKEN` | Bot token from BotFather | Message [@BotFather](https://t.me/BotFather) on Telegram |
| `GEMINI_API_KEY` | Google Gemini API key | [aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey) |

### Optional Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `GROUP_CHAT_ID` | Chat ID for auto-posting weekly leaderboards | None (disabled) |
| `DATA_DIR` | Directory for database and session files | `./data` |

---

## Getting Your Credentials

### 1. Telegram API Credentials (API_ID & API_HASH)

1. Go to [my.telegram.org](https://my.telegram.org)
2. Log in with your phone number
3. Click "API development tools"
4. Create a new application (any name/description)
5. Copy the `api_id` and `api_hash`

### 2. Bot Token (TELEGRAM_BOT_TOKEN)

1. Open Telegram and message [@BotFather](https://t.me/BotFather)
2. Send `/newbot`
3. Follow prompts to name your bot
4. Copy the token (looks like `123456789:ABCdefGHI...`)

### 3. Gemini API Key (GEMINI_API_KEY)

1. Go to [Google AI Studio](https://aistudio.google.com/app/apikey)
2. Sign in with Google
3. Click "Create API Key"
4. Copy the key

### 4. Group Chat ID (Optional)

To get a group's chat ID:
1. Add your bot to the group
2. Send a message in the group
3. Visit: `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates`
4. Find `"chat":{"id":-123456789}` - that negative number is your GROUP_CHAT_ID

---

## Deploy to Railway

### Step 1: Push to GitHub

```bash
git init
git add .
git commit -m "Initial commit"
git remote add origin https://github.com/YOUR_USERNAME/accountability-bot.git
git push -u origin main
```

### Step 2: Deploy on Railway

1. Go to [railway.app](https://railway.app) and sign in
2. Click "New Project" → "Deploy from GitHub repo"
3. Select your repository
4. Railway will auto-detect Python and deploy

### Step 3: Add Environment Variables

1. In Railway dashboard, click on your service
2. Go to **Variables** tab
3. Add each variable:

```
TELEGRAM_API_ID=12345678
TELEGRAM_API_HASH=abcdef1234567890abcdef1234567890
TELEGRAM_BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz
GEMINI_API_KEY=AIzaSy...
GROUP_CHAT_ID=-1001234567890
DATA_DIR=/app/data
```

### Step 4: Add Persistent Storage (Important!)

1. In Railway dashboard, click "New" → "Database" → "Add Volume"
2. Mount path: `/app/data`
3. This persists your SQLite database and Telegram session between deploys

### Step 5: Verify Deployment

1. Check the "Deployments" tab for build logs
2. Look for "Bot started successfully!" in logs
3. Message your bot on Telegram with `/start`

---

## Running Tests

```bash
# Run all tests
pytest

# Run with verbose output
pytest -v

# Run specific test file
pytest tests/test_database.py

# Run with coverage
pip install pytest-cov
pytest --cov=. --cov-report=html
```

### Test Structure

```
tests/
├── conftest.py          # Shared fixtures
├── test_database.py     # Database operations
├── test_gemini_client.py # LLM integration
├── test_handlers.py     # Command handlers
└── test_scheduler.py    # Scheduled tasks
```

---

## Project Structure

```
.
├── bot.py              # Main entry point
├── config.py           # Configuration & env vars
├── database.py         # SQLite operations
├── gemini_client.py    # Gemini LLM integration
├── handlers.py         # Telegram command handlers
├── scheduler.py        # Daily/weekly scheduled tasks
├── requirements.txt    # Python dependencies
├── .env.example        # Environment template
├── Procfile            # Railway process file
├── railway.json        # Railway configuration
├── nixpacks.toml       # Nixpacks build config
└── tests/              # Test suite
```

---

## Troubleshooting

### Bot not responding
- Check Railway logs for errors
- Verify all environment variables are set
- Ensure bot token is correct

### "Session file" errors on Railway
- Make sure you've added a volume mounted at `/app/data`
- Set `DATA_DIR=/app/data` in Railway variables

### Database resets after redeploy
- Add a Railway volume for persistent storage
- Mount at `/app/data`

### Gemini API errors
- Verify your API key is valid
- Check if you've exceeded quota
- Ensure the key has access to Gemini Pro model
