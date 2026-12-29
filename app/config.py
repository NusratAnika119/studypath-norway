"""App settings, read from environment variables (and a local .env file)."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

# Which model runs the agent: "gemini", "bedrock" or "mock" (no AI, for tests and demos without a key)
MODEL_PROVIDER = os.getenv("MODEL_PROVIDER", "bedrock").lower()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL_ID = os.getenv("GEMINI_MODEL_ID", "gemini-3.5-flash-lite")

BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "global.anthropic.claude-haiku-4-5-20251001-v1:0")
AWS_REGION = os.getenv("AWS_REGION", "eu-central-1")

# Limits that protect a free AI key when the app is public
CHAT_PER_HOUR = int(os.getenv("CHAT_PER_HOUR", "20"))  # chat messages per visitor per hour
CHAT_PER_DAY = int(os.getenv("CHAT_PER_DAY", "300"))  # chat messages for the whole site per day
